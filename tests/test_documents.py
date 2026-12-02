import io
from pathlib import Path
import pytest
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter
from docx import Document as Word
from referral_bot.documents import read_document, tesseract_path

@pytest.mark.parametrize('name,data', [('file.pdf',b'wrong'),('file.json',b'{broken'),('file.txt',b'\x00binary'),('file.png',b'not image'),('file.docx',b'not zip'),('file.exe',b'hello')])
def test_reject_invalid_content(name,data):
    result=read_document(name,data,'test')
    assert result.status == 'error' and result.error

def test_file_and_page_limits():
    assert read_document('huge.txt',b'a'*(20*1024*1024+1),'test').status == 'error'
    assert read_document('note.txt',b'Hello text','test',remaining=0).status == 'error'
    assert read_document('long.txt',b'a'*6001,'test',remaining=1).status == 'error'

def test_encrypted_pdf():
    pdf=PdfWriter(); pdf.add_blank_page(width=300,height=300); pdf.encrypt('secret')
    buf=io.BytesIO(); pdf.write(buf)
    result=read_document('locked.pdf',buf.getvalue(),'test')
    assert result.status == 'error' and 'Encrypted' in result.error

def test_docx_tables():
    doc=Word(); doc.add_paragraph('Synthetic referral')
    table=doc.add_table(rows=1,cols=2); table.cell(0,0).text='Patient name'; table.cell(0,1).text='Jordan Sample'
    buf=io.BytesIO(); doc.save(buf)
    result=read_document('sample.docx',buf.getvalue(),'test')
    assert result.status == 'complete'
    assert 'Patient name | Jordan Sample' in result.pages[0].text

def scanned_page():
    im=Image.new('RGB',(1800,900),'white'); draw=ImageDraw.Draw(im)
    font_path=Path('C:/Windows/Fonts/arial.ttf')
    font=ImageFont.truetype(str(font_path),36) if font_path.exists() else ImageFont.load_default(size=36)
    draw.multiline_text((80,80),'SYNTHETIC REFERRAL\nPatient name: Jordan Sample\nDate of birth: 1980-01-23\nPatient phone: 202-555-0123',font=font,fill='black',spacing=20)
    return im

@pytest.mark.skipif(not tesseract_path(), reason='Tesseract engine not installed')
@pytest.mark.parametrize('kind',['PNG','TIFF','PDF'])
def test_actual_ocr(kind):
    buf=io.BytesIO(); scanned_page().save(buf,format=kind)
    extension={'PNG':'.png','TIFF':'.tiff','PDF':'.pdf'}[kind]
    result=read_document('scan'+extension,buf.getvalue(),'test')
    assert result.status == 'complete', result.error
    assert 'Jordan Sample' in result.pages[0].text

def test_blank_image_fails(monkeypatch):
    import referral_bot.documents as module
    monkeypatch.setattr(module,'tesseract_path',lambda:None)
    buf=io.BytesIO(); Image.new('RGB',(100,100),'white').save(buf,format='PNG')
    result=read_document('blank.png',buf.getvalue(),'test')
    assert result.status == 'error'

def typed_pdf_with_image(width, height, x, y, font=True):
    """A 400x400 typed page carrying one image drawn at the given size and position."""
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject
    writer=PdfWriter(); page=writer.add_blank_page(width=400,height=400)
    image=DecodedStreamObject(); image.set_data(bytes([128])*16)
    image.update({NameObject('/Type'):NameObject('/XObject'),NameObject('/Subtype'):NameObject('/Image'),
                  NameObject('/Width'):NumberObject(4),NameObject('/Height'):NumberObject(4),
                  NameObject('/ColorSpace'):NameObject('/DeviceGray'),NameObject('/BitsPerComponent'):NumberObject(8)})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/XObject'):DictionaryObject({NameObject('/Im0'):writer._add_object(image)})})
    if font:
        page['/Resources'][NameObject('/Font')]=DictionaryObject({NameObject('/F1'):DictionaryObject({
            NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})})
    stream=DecodedStreamObject()
    stream.set_data(b'BT /F1 12 Tf 20 300 Td (Patient name: Synthetic Example referral document with enough readable text.) Tj ET '
                    + f'q {width} 0 0 {height} {x} {y} cm /Im0 Do Q'.encode())
    page[NameObject('/Contents')]=writer._add_object(stream)
    buf=io.BytesIO(); writer.write(buf)
    return buf.getvalue()


def test_typed_page_with_logo_keeps_its_text(monkeypatch):
    import referral_bot.documents as module
    called=[]
    monkeypatch.setattr(module,'ocr',lambda image:called.append(1) or 'OCR text that should never be used here')
    result=read_document('letterhead.pdf',typed_pdf_with_image(40,40,340,340),'logo')
    assert result.status == 'complete', result.error
    assert result.pages[0].method == 'pdf_text' and 'Synthetic Example' in result.pages[0].text
    assert not called


def test_unreadable_text_layer_with_logo_is_still_ocr(monkeypatch):
    import referral_bot.documents as module
    monkeypatch.setattr(module,'ocr',lambda image:'OCR reading of the page with a broken text layer')
    result=read_document('broken-font.pdf',typed_pdf_with_image(40,40,340,340,font=False),'broken')
    assert result.status == 'complete', result.error
    assert result.pages[0].method == 'ocr'


def test_page_sized_image_is_still_read_as_a_scan(monkeypatch):
    import referral_bot.documents as module
    monkeypatch.setattr(module,'ocr',lambda image:'OCR reading of the scanned synthetic page')
    result=read_document('searchable-scan.pdf',typed_pdf_with_image(400,400,0,0),'scan')
    assert result.status == 'complete', result.error
    assert result.pages[0].method == 'ocr'
    assert any('Mixed text/image' in warning for warning in result.pages[0].warnings)


def test_mixed_pdf(monkeypatch):
    import referral_bot.documents as module
    from pypdf.generic import DecodedStreamObject, NameObject
    writer=PdfWriter(); page=writer.add_blank_page(width=400,height=400)
    stream=DecodedStreamObject(); stream.set_data(b'BT /F1 12 Tf 20 300 Td (Patient name: Synthetic Example referral document with enough readable text.) Tj ET')
    page[NameObject('/Contents')]=writer._add_object(stream)
    writer.add_blank_page(width=400,height=400)
    buf=io.BytesIO(); writer.write(buf)
    monkeypatch.setattr(module,'ocr',lambda image:'OCR second page synthetic patient')
    result=read_document('mixed.pdf',buf.getvalue(),'mixed')
    assert result.status == 'complete', result.error
    assert len(result.pages)==2
    assert result.pages[1].method == 'ocr'
