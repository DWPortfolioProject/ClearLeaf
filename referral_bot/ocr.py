"""Local OCR with original-image coordinates. No language-model text correction."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OCR_VERSION = 'ocr-v3-orientation-fallback'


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
    else:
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
    if any(r['score']<.75 for r in regions): warnings.append('Some text has low OCR confidence. Check the original, especially names, doses, decimals and units.')
    text='\n'.join(lines)
    if len(''.join(text.split()))<12: raise ValueError('No usable text found. Supply a clearer copy.')
    return {'text':text,'regions':regions,'warnings':warnings,'width':size[0],'height':size[1]}
