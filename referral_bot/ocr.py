"""Local OCR with original-image coordinates. No language-model text correction."""
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OCR_VERSION = 'ocr-v4.6-identity-label-punctuation'

IDENTITY_LABEL = re.compile(r'^\s*(?:patient\s+(?:name|local\s+id|identifier|id|dob)|patient(?=\s*[:=])|date\s+of\s+birth|dob|birth\s+date|medical\s+record(?:\s+(?:no\.?|number))?|mrn|local\s+(?:patient\s+)?id)\b\s*[:=]?\s*',re.I)
DOSE_UNIT = r'(?:mg|mcg|[µμ]g|g|ml|units?|iu|mmol(?:/l)?)'


def nearby_text(region, reference_regions):
    left,top,right,bottom=region['box'];pad=max(2,(bottom-top)*.2)
    return ' '.join(r['text'] for r in reference_regions
                    if left-pad<=(r['box'][0]+r['box'][2])/2<=right+pad
                    and top-pad<=(r['box'][1]+r['box'][3])/2<=bottom+pad)


def align_word_spacing(text, reference):
    """Restore letter-word boundaries only when independent pixels yield identical characters."""
    def boundaries(value):
        characters=[];spaces=set()
        for char in value:
            if char.isspace():spaces.add(len(characters))
            else:characters.append(char)
        return ''.join(characters),spaces
    characters,spaces=boundaries(text);other,reference_spaces=boundaries(reference)
    if characters!=other:return text
    for index in spaces ^ reference_spaces:
        if 0<index<len(characters) and characters[index-1].isalpha() and characters[index].isalpha():
            if index in reference_spaces:spaces.add(index)
            else:spaces.discard(index)
    return ''.join((' ' if i in spaces and i else '')+char for i,char in enumerate(characters))


def critical_review_lines(lines, regions, engine, reference_regions=()):
    """Recognition scores are quality signals, never evidence a numeric fact is correct."""
    review=[];previous_identity_label=False
    for number,text in enumerate(lines,1):
        identity=IDENTITY_LABEL.match(text)
        dose=bool(re.search(r'(?<!\w)[0-9OQ@.,]+\s*'+DOSE_UNIT+r'\b',text,re.I))
        malformed=bool(re.search(r'(?<!\w)(?=[0-9OQ@.,]*[OQ@])[0-9OQ@.,]+\s*'+DOSE_UNIT+r'\b',text,re.I))
        critical=bool(identity or previous_identity_label or dose)
        weak=any(r['score']<.9 for r in regions if r['line']==number)
        corroborated=True
        if critical and engine=='rapidocr':
            primary=next((r for r in regions if r['line']==number),None)
            nearby=nearby_text(primary,reference_regions) if primary else ''
            reference=re.sub(r'\s+',' ',nearby).casefold()
            values=[]
            identity=IDENTITY_LABEL.match(text)
            if identity and label_remainder(text,identity):values.append(label_remainder(text,identity))
            elif previous_identity_label:values.append(text.strip())
            # "18/07/1958 (Age 67)": the date is the fact; the age printed after it is worked out from it.
            values=[re.sub(r'\s*\(\s*Age\s*\d{1,3}\s*\)\s*$','',value,flags=re.I) if re.match(r'\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\s*\(',value) else value for value in values]
            values.extend(m.group() for m in re.finditer(r'(?<!\w)[0-9OQ@.,]+\s*'+DOSE_UNIT+r'\b',text,re.I))
            # The second reading agrees when it has the same characters in the same order. A full stop it
            # adds after the value ("673539.") or a space it puts inside a number ("1 946") is not a different
            # reading; a decimal point followed by more digits ("5.5") still is.
            def agrees(value):
                spaced=identity_value and bool(re.fullmatch(r'[\d/.\- ]+',value))
                body=r'\s*'.join(re.escape(char) for char in re.sub(r'\s+','',value.casefold())) if spaced else r'\s*'.join(re.escape(word) for word in value.casefold().split())
                return bool(re.search(r'(?<![\w.])'+body+r'(?!\w|\.\w)',reference))
            identity_value=bool(identity or previous_identity_label)
            corroborated=bool(values) and all(agrees(value) for value in values)
            if primary:
                primary['corroborated']=corroborated
                primary['reference_text']=nearby
        disputed=any(r.get('numeric_disagreement') for r in regions if r['line']==number)
        if malformed or disputed or critical and (engine=='tesseract' or weak or not corroborated):review.append(number)
        previous_identity_label=bool(identity and not label_remainder(text,identity))
    return review


def label_remainder(text, identity):
    """What follows an identity label on its line. The full stop or colon that ends "Medical Record No.:"
    is part of the label, not a value."""
    return text[identity.end():].strip(' .:=\t')


def label_key(text):
    """Label text reduced to letters and digits, so "MedicareNo." and "Medicare No" compare equal."""
    return re.sub(r'[^a-z0-9]', '', text.casefold())


@lru_cache(maxsize=1)
def known_labels():
    from .extraction import ALIASES
    from .source_layout import META_LABELS, MEDICARE_LABELS, CONTEXT_LABELS, LETTER_SECTIONS, PRESCRIPTION_SECTIONS, ASSESSMENT_SECTIONS
    names = {name for values in ALIASES.values() for name in values} | set(META_LABELS) | MEDICARE_LABELS | set(CONTEXT_LABELS)
    names |= set(LETTER_SECTIONS) | set(PRESCRIPTION_SECTIONS) | set(ASSESSMENT_SECTIONS) | {
        'medical record no', 'medical record number', 'mrn', 'patient name', 'date of birth', 'requesting clinician',
        'specimen type', 'specimen received', 'specimen collected', 'lab ref', 'referring doctor', 'next of kin'}
    return {label_key(name) for name in names}


def is_label(text):
    """A form label standing on its own: a known label, or a short phrase ending in a colon or "No."."""
    text = text.strip()
    if label_key(text) in known_labels():
        return True
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z /()'&.-]{1,38}(?::|\bNo\.?)", text)) and len(text.split()) <= 5


def reading_order(regions, position=lambda box: box):
    """Order text regions the way a person reads a form: row by row, each label followed by its value.

    Rows are found from the boxes themselves (neighbours that overlap vertically), so a tilted scan
    or mixed text sizes cannot push the right-hand column ahead of the left. A label takes the value
    beside it, or the one beneath it when the form stacks labels over values; a wrapped value (an
    address continuing on the next row) stays with its first line. Regions are returned, never
    merged or dropped, and anything unexpected falls back to plain row order.
    """
    items = []
    for region in regions:
        left, top, right, bottom = position(region['box'])
        items.append({'region': region, 'left': left, 'top': top, 'right': right, 'bottom': bottom,
                      'height': max(1.0, bottom - top), 'label': is_label(region['text'])})
    if len(items) < 2:
        return list(regions)
    # 1. Rows: link each region to the nearest region on its left that it overlaps vertically.
    rows = []
    for item in sorted(items, key=lambda i: (i['left'], i['top'])):
        best = None
        for row in rows:
            other = row[-1]
            overlap = min(item['bottom'], other['bottom']) - max(item['top'], other['top'])
            if overlap >= .5 * min(item['height'], other['height']) and other['right'] <= item['left'] + .5 * item['height']:
                gap = item['left'] - other['right']
                if best is None or gap < best[0]:
                    best = (gap, row)
        if best:
            best[1].append(item)
        else:
            rows.append([item])
    # 2. Top-to-bottom order allowing for tilt: compare rows at the same horizontal position.
    slopes = sorted(((b['top'] + b['bottom']) - (a['top'] + a['bottom'])) / 2 / (b['left'] - a['left'])
                    for row in rows for a, b in zip(row, row[1:]) if b['left'] - a['left'] > 4 * a['height'])
    slope = slopes[len(slopes) // 2] if len(slopes) >= 3 and abs(slopes[len(slopes) // 2]) < .06 else 0.0
    level = lambda item: (item['top'] + item['bottom']) / 2 - slope * item['left']
    rows.sort(key=lambda row: min(level(item) for item in row))
    for index, row in enumerate(rows):
        for place, item in enumerate(row):
            item['row'], item['place'] = index, place
    # 3. Pair each label with its value: beside it, else beneath it.
    taken = set()
    def beneath(item, limit=1.6):
        """The unclaimed non-label region directly under this one, left-aligned or overlapping it."""
        for row in rows[item['row'] + 1:item['row'] + 3]:
            for other in row:
                aligned = abs(other['left'] - item['left']) <= 1.2 * item['height'] or (
                    min(other['right'], item['right']) - max(other['left'], item['left']) > .5 * min(other['right'] - other['left'], item['right'] - item['left']))
                if aligned and not other['label'] and id(other) not in taken and other['top'] - item['bottom'] <= limit * item['height']:
                    return other
        return None
    for row in rows:
        for place, item in enumerate(row):
            if not item['label']:
                continue
            beside = row[place + 1] if place + 1 < len(row) else None
            value = beside if beside and not beside['label'] and id(beside) not in taken else None
            if value is None:
                value = beneath(item)
                # A stacked value belongs to this label only if no label sits directly beside the value.
                if value and value['place'] and rows[value['row']][value['place'] - 1]['label']:
                    value = None
            if value is not None:
                item['value'] = value
                taken.add(id(value))
    # 4. A wrapped value continues on the next row under its first line, with no label of its own.
    for row in rows:
        for item in row:
            value = item.get('value')
            chain = []
            while value is not None:
                more = beneath(value, limit=.6)
                # Only a line with nothing to its left is a continuation; otherwise whatever sits to
                # its left is its own label, whether or not that label is one we know.
                if more is None or more['place'] != 0:
                    break
                taken.add(id(more))
                chain.append(more)
                value = more
            item['continued'] = chain
    ordered = []
    for row in rows:
        for item in row:
            if id(item) in taken:
                continue
            ordered.append(item)
            if item.get('value') is not None:
                ordered.append(item['value'])
                ordered.extend(item['continued'])
    if len(ordered) != len(items) or len({id(i) for i in ordered}) != len(items):
        return list(regions)
    return [item['region'] for item in ordered]


def recover_labelled_regions(prepared, inverse, size, regions, reference_regions, limit=6):
    """Re-read bounded image crops; an independent reading must agree exactly."""
    from .extraction import ALIASES
    labels={label.casefold() for names in ALIASES.values() for label in names}|{'source context'}
    groups={}
    for word in reference_regions:
        groups.setdefault(tuple(word['group']),[]).append(word)
    attempts=0
    for words in groups.values():
        reference=' '.join(w['text'] for w in words)
        label,separator,value=reference.partition(':')
        if not separator or label.casefold().strip() not in labels:continue
        box=[min(w['box'][0] for w in words),min(w['box'][1] for w in words),max(w['box'][2] for w in words),max(w['box'][3] for w in words)]
        matches=[r for r in regions if min(r['box'][3],box[3])-max(r['box'][1],box[1]) > .5*min(r['box'][3]-r['box'][1],box[3]-box[1])
                 and min(r['box'][2],box[2])>max(r['box'][0],box[0])]
        if len(matches)>1:continue  # Never merge independently detected columns.
        original=matches[0] if matches else None
        if original:
            original['reference_text']=reference
            a=''.join(original['text'].split()).casefold();b=''.join(reference.split()).casefold()
            if a==b:
                if label.casefold().strip() in ('referring organization','receiving clinic') and original['text']!=reference:
                    original.update(primary_text=original['text'],text=reference,spacing_adjusted=True)
                continue
        if attempts>=limit or min(w['score'] for w in words)<60 or sum(w['score'] for w in words)/len(words)<85:continue
        attempts+=1
        pb=[min(w['prepared_box'][0] for w in words),min(w['prepared_box'][1] for w in words),max(w['prepared_box'][2] for w in words),max(w['prepared_box'][3] for w in words)]
        pad=max(8,round((pb[3]-pb[1])*.35))
        bounds=(max(0,int(pb[0]-pad)),max(0,int(pb[1]-pad)),min(prepared.width,int(pb[2]+pad)),min(prepared.height,int(pb[3]+pad)))
        crop=prepared.crop(bounds)
        result=rapid_engine()(np.asarray(crop))
        text=' '.join(result.txts or [])
        if ' '.join(text.split()).casefold()!=' '.join(reference.split()).casefold():continue
        if not result.scores or min(result.scores)<.9:continue
        replacement=dict(box=box,score=float(min(result.scores)),text=text,reference_text=reference,crop_text=text,recovery_method='independent_crop_agreement')
        if original:
            replacement.update(primary_text=original['text'],primary_box=original['box'],primary_score=original['score'])
            old_label,sep,old_value=original['text'].partition(':')
            critical=bool(IDENTITY_LABEL.match(reference) or re.search(r'\d\s*'+DOSE_UNIT+r'\b',reference,re.I))
            if critical and sep and ''.join(old_value.split()).casefold()!=''.join(value.split()).casefold():
                original['numeric_disagreement']=True
                continue
            regions[regions.index(original)]=replacement
        else:
            regions.append(replacement)
    # Reading order uses deskewed/oriented coordinates; source coordinates stay unchanged.
    forward=np.linalg.inv(inverse)
    def reading_position(region):
        left,top,right,bottom=region['box']
        points=(forward@np.array([[left,right],[top,bottom],[1,1]])).T
        return round(float(points[:,1].mean())/15),float(points[:,0].mean())
    regions.sort(key=reading_position)
    def deskewed(box):
        left,top,right,bottom=box
        points=(forward@np.array([[left,right],[top,bottom],[1,1]])).T
        return float(points[:,0].min()),float(points[:,1].min()),float(points[:,0].max()),float(points[:,1].max())
    try:
        regions[:]=reading_order(regions,deskewed)
    except Exception:
        pass  # keep plain row order rather than lose the page
    for number,region in enumerate(regions,1):
        region['line']=number
        if region['score']<.75:region['boundary_review']=True
    return [r['text'] for r in regions]


def fallback_orientation(image):
    import pytesseract
    preview = image.copy()
    preview.thumbnail((1600, 1600))
    scores = []
    for angle in (0, 90, 180, 270):
        try:
            data = pytesseract.image_to_data(preview.rotate(-angle, expand=True), lang='eng',
                config='--psm 6', output_type=pytesseract.Output.DICT, timeout=15)
            words = [(len(text), float(conf)) for text, conf in zip(data['text'], data['conf'])
                     if len(text.strip()) >= 2 and float(conf) >= 0]
            score = sum(length * conf for length, conf in words) / sum(length for length, _ in words) if len(words) >= 8 else 0
        except (pytesseract.TesseractError, RuntimeError):
            score = 0
        scores.append((angle, score))
        if angle == 0 and score >= 85:
            return 0
    best_angle, best_score = max(scores, key=lambda item: item[1])
    return best_angle if best_score >= 50 and best_score >= scores[0][1] + 10 else 0


def prepare(image, executable):
    import cv2
    import pytesseract
    image=ImageOps.exif_transpose(image).convert('RGB')
    if image.width*image.height>40_000_000: raise ValueError('Image exceeds 40 megapixels.')
    original_size=image.size
    transform=np.eye(3)
    array=np.asarray(image)
    pytesseract.pytesseract.tesseract_cmd=executable
    osd = {}
    try:
        osd=pytesseract.image_to_osd(image,output_type=pytesseract.Output.DICT,timeout=15)
        angle=int(osd.get('rotate',0)) if float(osd.get('orientation_conf',0))>=5 else 0
    except pytesseract.TesseractError:
        angle=0
    except RuntimeError:
        angle=0
    if not angle and float(osd.get('orientation_conf', 0)) < 5:
        angle=fallback_orientation(image)
    if angle:
        h,w=array.shape[:2]
        if angle==90: matrix=np.array([[0,-1,h-1],[1,0,0],[0,0,1]],dtype=float); array=cv2.rotate(array,cv2.ROTATE_90_CLOCKWISE)
        elif angle==180: matrix=np.array([[-1,0,w-1],[0,-1,h-1],[0,0,1]],dtype=float); array=cv2.rotate(array,cv2.ROTATE_180)
        elif angle==270: matrix=np.array([[0,1,0],[-1,0,w-1],[0,0,1]],dtype=float); array=cv2.rotate(array,cv2.ROTATE_90_COUNTERCLOCKWISE)
        else: matrix=np.eye(3)
        transform=matrix@transform
    gray=cv2.cvtColor(array,cv2.COLOR_RGB2GRAY)
    edges=cv2.Canny(gray,80,160)
    lines=cv2.HoughLinesP(edges,1,np.pi/180,100,minLineLength=gray.shape[1]//5,maxLineGap=12)
    if lines is not None:
        angles=[np.degrees(np.arctan2(y2-y1,x2-x1)) for x1,y1,x2,y2 in lines.reshape(-1,4) if x2!=x1]
        angles=[a for a in angles if abs(a)<=3]
        skew=float(np.median(angles)) if angles else 0
        if .2<=abs(skew)<=3:
            h,w=gray.shape
            matrix=cv2.getRotationMatrix2D((w/2,h/2),skew,1)
            gray=cv2.warpAffine(gray,matrix,(w,h),flags=cv2.INTER_CUBIC,borderValue=255)
            transform=np.vstack([matrix,[0,0,1]])@transform
    image=ImageOps.autocontrast(Image.fromarray(gray))
    if image.width<1600:
        scale=min(2,1600/image.width); size=(round(image.width*scale),round(image.height*scale)); image=image.resize(size)
        transform=np.diag([size[0]/gray.shape[1],size[1]/gray.shape[0],1])@transform
    return image,np.linalg.inv(transform),original_size


def original_box(points,inverse,size):
    points=np.asarray(points,dtype=float).reshape(-1,2)
    mapped=(inverse@np.c_[points,np.ones(len(points))].T).T[:,:2]
    return [max(0,float(mapped[:,0].min())),max(0,float(mapped[:,1].min())),min(size[0],float(mapped[:,0].max())),min(size[1],float(mapped[:,1].max()))]


@lru_cache(maxsize=1)
def rapid_engine():
    folder=ROOT/'vendor/rapidocr'
    manifest_path=folder/'models.json'
    if not manifest_path.is_file(): raise ValueError('RapidOCR models are missing. Prepare the offline OCR assets before selecting RapidOCR.')
    manifest=json.loads(manifest_path.read_text())
    params={'Global.text_score':0.0,'Global.log_level':'error','EngineConfig.onnxruntime.intra_op_num_threads':4,'EngineConfig.onnxruntime.inter_op_num_threads':1}
    for task,record in manifest.items():
        path=folder/record['filename']
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']: raise ValueError('Missing or damaged local OCR model: '+str(path))
        params[task+'.model_path']=str(path)
    from rapidocr import RapidOCR
    return RapidOCR(params=params)


def recognize(image,engine,executable):
    import pytesseract
    prepared,inverse,size=prepare(image,executable)
    lines=[]; regions=[]; warnings=[]
    if engine=='rapidocr':
        result=rapid_engine()(np.asarray(prepared))
        boxes=result.boxes if result.boxes is not None else []
        entries=sorted(zip(boxes,result.txts or [],result.scores or []),key=lambda r:(round(float(np.asarray(r[0])[:,1].mean())/15),float(np.asarray(r[0])[:,0].min())))
        # Keep detections including low-confidence results; staff sees uncertainty.
        for box,text,score in entries:
            if not text.strip(): continue
            lines.append(text)
            regions.append({'line':len(lines),'box':original_box(box,inverse,size),'score':float(score),'text':text})
        # Independent image reading checks critical values; disagreements are never guessed away.
        reference_regions=[]
        try:
            reference=pytesseract.image_to_data(prepared,lang='eng',config='--psm 3',output_type=pytesseract.Output.DICT,timeout=60)
            for i,word in enumerate(reference['text']):
                if not word.strip():continue
                x,y,w,h=(reference[k][i] for k in ('left','top','width','height'))
                reference_regions.append({'text':word,'box':original_box([[x,y],[x+w,y+h]],inverse,size),
                    'prepared_box':[x,y,x+w,y+h],'score':float(reference['conf'][i]),
                    'group':[reference[k][i] for k in ('block_num','par_num','line_num')]})
        except (pytesseract.TesseractError,RuntimeError):
            warnings.append('The independent OCR check failed. Critical values need original-source verification.')
    else:
        reference_regions=[]
        data=pytesseract.image_to_data(prepared,lang='eng',config='--psm 3',output_type=pytesseract.Output.DICT,timeout=60)
        groups={}
        for i,text in enumerate(data['text']):
            if not text.strip(): continue
            group=(data['block_num'][i],data['par_num'][i],data['line_num'][i])
            groups.setdefault(group,[]).append(i)
        for indices in groups.values():
            text=' '.join(data['text'][i] for i in indices)
            lines.append(text)
            for i in indices:
                x,y,w,h=(data[k][i] for k in ('left','top','width','height'))
                regions.append({'line':len(lines),'box':original_box([[x,y],[x+w,y+h]],inverse,size),'score':max(0,float(data['conf'][i]))/100,'text':data['text'][i]})
    if engine=='rapidocr':
        lines=recover_labelled_regions(prepared,inverse,size,regions,reference_regions)
        if any(r.get('recovery_method') for r in regions):
            warnings.append('Some labelled regions were recovered using matching independent image readings. Original readings are retained for source review.')
        previous_identifier_label=False
        for region in regions:
            original=region['text'];reference=nearby_text(region,reference_regions)
            identifier=IDENTITY_LABEL.match(original) or IDENTITY_LABEL.match(reference) or re.match(r'^\s*(?:provider|medicare|accession|member|policy|medical record)\b',reference,re.I)
            aligned=original if identifier or previous_identifier_label else align_word_spacing(original,reference)
            previous_identifier_label=bool(identifier and not re.search(r'[:=]\s*\S',reference) and len(reference.split())<=4)
            if aligned!=original:
                region.update(primary_text=original,reference_text=reference,spacing_adjusted=True,text=aligned)
                lines[region['line']-1]=aligned
        if any(r.get('spacing_adjusted') for r in regions):
            warnings.append('Word spacing was cross-checked against an independent OCR reading. Original readings are retained; check the original image.')
    if any(r['score']<.75 for r in regions): warnings.append('Some text has low OCR confidence. Check the original, especially names, doses, decimals and units.')
    review_lines=critical_review_lines(lines,regions,engine,reference_regions)
    if review_lines:
        warnings.append('Scanned identifiers or numeric values need an original-source check. Unverified readings are withheld from accepted facts.')
    for region in regions:
        if region['line'] in review_lines:region['requires_review']=True
    text='\n'.join(lines)
    if len(''.join(text.split()))<12: raise ValueError('No usable text found. Supply a clearer copy.')
    return {'text':text,'regions':regions,'warnings':warnings,'width':size[0],'height':size[1],
            'ocr_engine':engine,'ocr_review_lines':review_lines}
