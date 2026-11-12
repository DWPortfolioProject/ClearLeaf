import hashlib
import io
import json
import os
import re
import sqlite3
import time
import uuid
from html import escape
from datetime import datetime
from pathlib import Path
import streamlit as st
from referral_bot.storage import Store
from referral_bot.documents import PDF_LOCK
from referral_bot.extraction import MODEL, REFINED_MODEL
from referral_bot.service import add_upload, process, diagnostics
from referral_bot.models import CaseReview, Evidence, FIELDS, GROUPS, SCHEMA_VERSION, unassessed_fields
from referral_bot.rules import review, intake_summary, load_policy
from referral_bot.policy import policy_digest
from referral_bot.completeness import make_verification, VERIFICATION_FIELDS
from referral_bot.checklist_ui import render_office_checklist
from referral_bot.workbench import (GROUP_LABELS, LONG_FIELDS, field_label, group_for,
                                    make_draft, draft_changed, apply_draft_change, queue_status, source_text,
                                    rebase_draft, field_sections)

ROOT = Path(__file__).resolve().parent
ACTIVE_MODEL = os.environ.get('REFERRAL_MODEL', MODEL)
MODEL_LABEL = 'Revised QLoRA Qwen3 8B' if ACTIVE_MODEL == REFINED_MODEL else 'Qwen3 8B'
DATA = Path(os.environ.get('REFERRAL_DATA_DIR', ROOT / 'data'))
st.set_page_config(page_title='Clear Leaf', page_icon=str(ROOT / 'assets/clear-leaf-mark.png'),
                   layout='wide', initial_sidebar_state='expanded')
st.html(ROOT / 'assets/workbench.css')


def safe_text(value):
    return re.sub(r'([\\`*_{}\[\]()#+.!|<>-])', r'\\\1', str(value))


@st.cache_resource
def initialize(path, storage_version):
    store = Store(path)
    store.recover_jobs()
    return store


@st.cache_data(max_entries=6, show_spinner=False)
def page_image(path, filename, number, content_hash):
    # Immutable originals are keyed by content hash, without rehashing their bytes on each edit.
    original = Path(path).read_bytes()
    if filename.lower().endswith('.pdf'):
        import pypdfium2 as pdfium
        with PDF_LOCK, pdfium.PdfDocument(original) as pdf:
            page = pdf[number - 1]
            try:
                bitmap = page.render(scale=min(1.6, 1800 / max(page.get_width(), page.get_height())))
                try:
                    buffer = io.BytesIO()
                    bitmap.to_pil().save(buffer, format='PNG')
                    return buffer.getvalue()
                finally:
                    bitmap.close()
            finally:
                page.close()
    from PIL import Image
    with Image.open(io.BytesIO(original)) as image:
        image.seek(number - 1)
        buffer = io.BytesIO()
        image.save(buffer, format='PNG')
        return buffer.getvalue()


def select_case(case_id=None):
    if st.session_state.get('queue_mode') == 'setup':
        st.session_state.queue_mode = 'all'
    if case_id and case_id != st.session_state.get('case_id'):
        st.session_state['source_open_' + case_id] = False
    st.session_state.case_id = case_id
    st.session_state.scroll_request = ('referral-header' if case_id else 'workspace-start', time.monotonic_ns())
    if case_id is None:
        st.session_state.queue_mode = 'all'
    st.session_state.upload_generation = st.session_state.get('upload_generation', 0) + 1


def change_queue(mode):
    st.session_state.queue_mode = mode
    if mode == 'trash':
        st.session_state.case_id = None
    st.session_state.scroll_request = ('referral-header' if st.session_state.get('case_id') and mode != 'setup' else 'workspace-start', time.monotonic_ns())


def update_draft(draft_key, section, widget_key, field=None):
    if widget_key in st.session_state:
        if apply_draft_change(st.session_state.review_drafts, draft_key, section,
                              st.session_state[widget_key], field):
            try:
                draft = st.session_state.review_drafts[draft_key]
                cid = draft_key.split('_', 1)[0]
                if draft_changed(draft):
                    store.save_working_draft(cid, draft_key, draft)
                else:
                    store.delete_working_draft(cid, draft_key)
                st.session_state.pop('draft_save_error', None)
            except (sqlite3.Error, OSError, ValueError) as exc:
                st.session_state.draft_save_error = str(exc)


def replace_draft(case_id, draft, previous_key):
    key = case_id + '_' + uuid.uuid4().hex
    store.save_working_draft(case_id, key, draft, replaces=previous_key)
    st.session_state.review_drafts.pop(st.session_state.active_drafts.get(case_id), None)
    st.session_state.review_drafts[key] = draft
    st.session_state.active_drafts[case_id] = key


def focus_field(case_id, field):
    st.session_state['group_' + case_id] = group_for(field)
    st.session_state.scroll_request = ('field-' + field, time.monotonic_ns())


def open_source(case_id, field=None, evidence=None, document_id=None, page=1):
    if field in FIELDS:
        st.session_state['evidence_' + case_id] = field
    st.session_state['source_selection_' + case_id] = {
        'field': field, 'evidence': evidence, 'document_id': document_id, 'page': page}
    st.session_state['source_open_' + case_id] = True
    st.session_state.scroll_request = ('source-documents', time.monotonic_ns())


def scroll_to_requested_section():
    request = st.session_state.pop('scroll_request', None)
    if not request:
        return
    target, nonce = request
    st.html('''<script>(() => {
      const target = TARGET, nonce = NONCE;
      const reveal = () => {
        const anchor = document.getElementById(target);
        if (!anchor) return false;
        // Native expanders finish opening and restoring focus after their DOM arrives.
        setTimeout(() => {
          if (!anchor.isConnected) return;
          const field = anchor.closest('[class*="st-key-field_"]');
          const control = field ? field.querySelector('input,textarea') : anchor;
          if (!field) anchor.tabIndex = -1;
          anchor.scrollIntoView({block:'start', behavior:'instant'});
          control?.focus({preventScroll:true});
        }, 220);
        return true;
      };
      requestAnimationFrame(() => {
        if (reveal()) return;
        const observer = new MutationObserver(() => { if (reveal()) observer.disconnect(); });
        observer.observe(document.body, {childList:true, subtree:true});
        setTimeout(() => observer.disconnect(), 5000);
      });
    })();</script>'''.replace('TARGET', json.dumps(target)).replace('NONCE', str(nonce)), unsafe_allow_javascript=True)


def clear_case_state(case_id):
    st.session_state.review_drafts = {k: v for k, v in st.session_state.review_drafts.items() if not k.startswith(case_id + '_')}
    st.session_state.get('dirty_cases', {}).pop(case_id, None)
    st.session_state.active_drafts.pop(case_id, None)
    if st.session_state.get('delete_pending') == case_id:
        st.session_state.pop('delete_pending', None)
    for document in store.documents(case_id):
        st.session_state.pop('exclusion_' + document.document_id, None)
    for key in list(st.session_state):
        if case_id in key and key not in ('review_drafts', 'dirty_cases'):
            del st.session_state[key]


def restore_referral(case_id):
    try:
        store.restore_case(case_id)
        st.session_state.pop('last_trashed', None)
        st.session_state.queue_mode = 'all'
        select_case(case_id)
        st.session_state.flash = 'Referral restored with its documents and saved review history.'
    except ValueError as exc:
        st.session_state.flash = str(exc)


def cancel_delete():
    st.session_state.pop('delete_pending', None)


@st.dialog('Delete referral', on_dismiss=cancel_delete)
def confirm_delete(case_id):
    record = store.get(case_id)
    st.write('Move **' + safe_text(record['title']) + '** to Trash? Its documents and saved reviews can be restored.')
    cancel, move = st.columns(2)
    if cancel.button('Cancel', width='stretch'):
        cancel_delete()
        st.rerun()
    if move.button('Move to Trash', type='primary', width='stretch'):
        try:
            if st.session_state.get('dirty_cases', {}).get(case_id):
                raise ValueError('Save or discard your edits before deleting this referral.')
            store.trash_case(case_id)
            cancel_delete()
            clear_case_state(case_id)
            st.session_state.last_trashed = (case_id, record['title'])
            select_case()
            st.rerun()
        except ValueError as exc:
            st.error(safe_text(exc))


def discard_draft(draft_key):
    if draft_key not in st.session_state.review_drafts:
        return
    cid = draft_key.split('_', 1)[0]
    store.delete_working_draft(cid, draft_key)
    st.session_state.active_drafts.pop(cid, None)
    st.session_state.review_drafts.pop(draft_key, None)
    st.session_state.pop('draft_save_error', None)


def run_processing(case_id):
    with st.status('Reading documents and checking the referral…', expanded=True) as status:
        try:
            process(store, case_id, engine, progress=st.write)
            status.update(label='Extraction finished — check the source and results', state='complete')
        except Exception as exc:
            status.update(label='Processing needs attention', state='error')
            st.error(safe_text(exc))


def attach_documents(case_id=None, disabled=False):
    uploads = st.file_uploader('Choose referral and supporting documents', accept_multiple_files=True,
        type=['pdf', 'png', 'jpg', 'jpeg', 'tif', 'tiff', 'docx', 'txt', 'json'],
        key='uploads_' + str(st.session_state.get('upload_generation', 0)), disabled=disabled,
        help='Printed English · 20MB per file · 50 pages per case. Processing starts automatically.')
    if disabled or not uploads:
        return
    signature = hashlib.sha256(b''.join(hashlib.sha256(u.getvalue()).digest() for u in uploads)).hexdigest()
    upload_key = str(st.session_state.get('upload_generation', 0)) + signature
    if st.session_state.get('last_upload') == upload_key:
        return
    cid = case_id or store.new_case()
    st.session_state.case_id = cid
    changed = False
    for upload in uploads:
        try:
            changed |= add_upload(store, cid, upload.name, upload.getvalue())
        except (ValueError, OSError) as exc:
            st.error(safe_text(f'{upload.name}: {exc}'))
    st.session_state.last_upload = upload_key
    if changed:
        run_processing(cid)
    st.rerun()


def render_source(documents, raw, case_id, revision):
    st.html('<h2 id="source-documents" tabindex="-1">Source documents</h2>')
    active = [d for d in documents if d.status != 'excluded' and d.pages]
    if not active:
        st.info('No readable source is available. Check document errors and recovery options.')
        return
    active_by_id = {d.document_id: d for d in active}
    with st.popover('Source options', icon=':material/tune:', width='stretch'):
        field = st.selectbox('Find evidence for', FIELDS, format_func=field_label, key='evidence_' + case_id,
            on_change=lambda: st.session_state.pop('source_selection_' + case_id, None))
        candidates = [c for c in raw.facts.candidates if c.field == field and c.evidence.document_id in active_by_id] if raw else []
        ev = 0
        if len(candidates) > 1:
            ev = st.selectbox('Evidence passage', range(len(candidates)),
                format_func=lambda i: active_by_id[candidates[i].evidence.document_id].filename + f' · page {candidates[i].evidence.page} · {i + 1}',
                key=f'passage_{case_id}_{revision}_{field}',
                on_change=lambda: st.session_state.pop('source_selection_' + case_id, None))
        anchor = candidates[ev].evidence if candidates else None
        selection = st.session_state.get('source_selection_' + case_id) or {}
        if selection.get('field') not in (None, field):
            selection = {}
        if selection.get('evidence'):
            anchor = Evidence.model_validate(selection['evidence'])
        elif selection.get('document_id'):
            anchor = None
        default = next((i for i, d in enumerate(active) if anchor and d.document_id == anchor.document_id), 0)
        if selection.get('document_id') in active_by_id:
            default = active.index(active_by_id[selection['document_id']])
        selection_key = hashlib.sha256(json.dumps(selection, sort_keys=True).encode()).hexdigest()[:10]
        prefix = f'source_{case_id}_{revision}_{field}_{ev}_{selection_key}'
        controls = st.columns([3, 1])
        doc_index = controls[0].selectbox('Document', range(len(active)), index=default,
            format_func=lambda i: active[i].filename, key=prefix + '_document')
        doc = active[doc_index]
        number = controls[1].number_input('Page', 1, len(doc.pages),
            min(anchor.page, len(doc.pages)) if anchor and anchor.document_id == doc.document_id else min(selection.get('page', 1), len(doc.pages)),
            key=prefix + '_' + doc.document_id + '_page')
    page = doc.pages[number - 1]
    on_page = anchor if anchor and anchor.document_id == doc.document_id and anchor.page == number else None
    st.caption(f'{doc.filename} · Page {number} of {len(doc.pages)}')
    if on_page:
        st.caption(f'{field_label(field)} · Page {number}, lines {on_page.line}–{on_page.end_line or on_page.line}')
    else:
        st.caption('No extracted evidence for this field on the displayed page. Inspect the source before adding a value.')
    for warning in page.warnings:
        st.warning(safe_text(warning))
    source_tab, original_tab = st.tabs(['Source text', 'Original document'],
        key='source_tabs_' + case_id, on_change='rerun')
    with source_tab:
        full = st.checkbox('Show full page', value=not bool(on_page), key=prefix + '_full')
        st.html(source_text(page, on_page, full))
        st.caption('Highlighted text supports the selected field. OCR text may contain recognition errors.')
    with original_tab:
        if original_tab.open:
            original_path = DATA / doc.original_path
            if doc.filename.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff')):
                try:
                    st.image(page_image(str(original_path), doc.filename, number, doc.sha256), width='stretch')
                except Exception as exc:
                    st.error(safe_text(f'Cannot display this original page: {exc}. Download the original below.'))
            else:
                st.text(page.text)
            st.download_button('Download original', original_path.read_bytes, file_name=doc.filename,
                key=prefix + '_original', icon=':material/download:', on_click='ignore')


store = initialize(str(DATA), 4)
st.session_state.setdefault('review_drafts', {})
st.session_state.setdefault('active_drafts', {})
st.session_state.setdefault('queue_mode', 'all')
# Keep an unsaved office checklist when staff briefly return to a referral.
for key in list(st.session_state):
    if key.startswith('policy_') and not key.endswith('_remove'):
        st.session_state[key] = st.session_state[key]
current = st.session_state.get('case_id')
try:
    case = store.get(current) if current else None
except ValueError:
    case = None
if current and (case is None or case['deleted_at'] is not None):
    clear_case_state(current)
    select_case()
    current, case = None, None
    st.session_state.flash = 'This referral is no longer in the active queue. Check Trash to restore it.'
cases = store.list_cases(trashed=st.session_state.queue_mode == 'trash')
result = CaseReview.model_validate_json(case['result']) if case and case['result'] else None
policy = load_policy()
current_checklist = bool(result and result.schema_version >= SCHEMA_VERSION and result.metadata.get('policy_digest') == policy_digest(policy))
if result and result.schema_version < SCHEMA_VERSION:
    for field in unassessed_fields(result.schema_version):
        result.facts.states[field] = 'not_assessed'
draft_key = st.session_state.active_drafts.get(current)
draft = st.session_state.review_drafts.get(draft_key)
if draft and result and draft.get('revision') != case['revision'] and not draft_changed(draft, case, result):
    st.session_state.review_drafts.pop(draft_key, None)
    draft = None
if draft is None and result:
    draft_key = current + '_' + uuid.uuid4().hex
    draft = st.session_state.review_drafts[draft_key] = make_draft(case, result)
    st.session_state.active_drafts[current] = draft_key
if draft and result:
    defaults = make_draft(case, result)
    for section,value in defaults.items():
        draft.setdefault(section,value)
    for field,value in defaults['values'].items():
        draft['values'].setdefault(field,value)
        draft['base_values'].setdefault(field, value)
dirty = bool(draft and draft_changed(draft, case, result))
stale_draft = bool(dirty and draft['revision'] != case['revision'])
recoverable_cases = store.recoverable_cases()
st.session_state.setdefault('dirty_cases', {})
if current:
    st.session_state.dirty_cases[current] = dirty
with st.sidebar:
    with st.container(key='sidebar_layout'):
        rail, queue = st.columns([1, 3.45], gap=None)
        with rail:
            with st.container(key='action_rail'):
                st.image(str(ROOT / 'assets/clear-leaf-mark.png'), width=48)
                st.button('New', key='nav_new', icon=':material/add:', on_click=select_case, width='stretch', help='New referral')
                st.button('Queue', key='nav_queue', icon=':material/inbox:', on_click=change_queue,
                    args=('all',), width='stretch', type='primary' if st.session_state.queue_mode == 'all' else 'secondary')
                st.button('Reviewed', key='nav_reviewed', icon=':material/bookmark:', on_click=change_queue,
                    args=('reviewed',), width='stretch', type='primary' if st.session_state.queue_mode == 'reviewed' else 'secondary')
                st.button('Trash', key='nav_trash', icon=':material/delete:', on_click=change_queue,
                    args=('trash',), width='stretch', type='primary' if st.session_state.queue_mode == 'trash' else 'secondary')
                st.button('Setup', key='nav_setup', icon=':material/settings:',
                    on_click=change_queue, args=('setup',), width='stretch')
        with queue:
            st.html('<div class="brand-name">Clear <span>Leaf</span></div>')
            st.html('<h2 class="queue-heading">' + ('Trash' if st.session_state.queue_mode == 'trash' else 'Referral queue') + '</h2>')
            search = st.text_input('Find a referral', label_visibility='collapsed',
                placeholder='Find a referral', icon=':material/search:', key='queue_search')
            filtered = [c for c in cases if search.casefold() in c['title'].casefold()
                        and (st.session_state.queue_mode != 'reviewed' or
                             (queue_status(c) == 'Reviewed' and c['id'] not in recoverable_cases and not st.session_state.dirty_cases.get(c['id'])))]
            with st.container(key='queue_list'):
                if st.session_state.queue_mode == 'trash':
                    st.caption(f'{len(filtered)} recoverable referral{"s" if len(filtered) != 1 else ""}. Restore from the main workspace.')
                for entry in ([] if st.session_state.queue_mode == 'trash' else filtered[:50]):
                    status = 'Unsaved changes' if st.session_state.dirty_cases.get(entry['id']) else 'Recoverable edits' if entry['id'] in recoverable_cases else queue_status(entry)
                    label = '**' + safe_text(entry['title']) + '**  \n' + status
                    st.button(label, key='case_' + entry['id'], on_click=select_case,
                        args=(entry['id'],), type='primary' if entry['id'] == current else 'secondary', width='stretch')
                if not filtered:
                    st.caption('No matching referrals.' if cases else 'Attach a referral to get started.')
                if len(filtered) > 50:
                    st.caption('Showing 50 newest matches. Search to find an older referral.')
            with st.expander('Local setup and diagnostics', expanded=st.session_state.get('show_setup', False)):
                st.caption(MODEL_LABEL + (' · thinking off · experimental' if ACTIVE_MODEL == REFINED_MODEL else ' · thinking enabled') + ' · local inference')
                engine_name = st.radio('Evaluation engine', [MODEL_LABEL, 'Deterministic baseline'],
                    help='The baseline is an explicit comparison engine, not a model replacement.')
                if st.button('Check local setup'):
                    st.json(diagnostics(DATA))
            st.caption('Local processing · Staff review required')
engine = 'baseline' if engine_name == 'Deterministic baseline' else 'ollama'

if st.session_state.queue_mode == 'setup':
    st.button('Back to referral' if current else 'Back to referrals', on_click=change_queue, args=('all',))
    render_office_checklist()
    scroll_to_requested_section()
    st.stop()

st.html('<div class="workbench-topbar"><span>Referrals <span class="chevron">/</span> '
        + escape(case['title'] if case else 'New referral')
        + '</span><span>Offline workspace · Staff review required</span></div>')

with st.container(key='flash_notice'):
    if st.session_state.get('flash'):
        st.info(safe_text(st.session_state.pop('flash')))
if st.session_state.get('last_trashed'):
    deleted_id, deleted_title = st.session_state.last_trashed
    with st.container(key='undo_notice'):
        message, undo = st.columns([6, 1], vertical_alignment='center')
        message.success('Moved ' + safe_text(deleted_title) + ' to Trash. Its documents and reviews are retained.')
        undo.button('Undo', on_click=restore_referral, args=(deleted_id,), width='stretch')

if st.session_state.queue_mode == 'trash':
    st.title('Trash', anchor='workspace-start')
    st.write('Deleted referrals are kept here until you restore them. Nothing is permanently erased.')
    if not filtered:
        st.info('No matching referrals in Trash.' if search else 'Trash is empty.')
    for entry in filtered:
        with st.container(border=True, key='trash_' + entry['id']):
            title, restore = st.columns([5, 1], vertical_alignment='center')
            title.markdown('**' + safe_text(entry['title']) + '**')
            title.caption('Moved to Trash: ' + datetime.fromisoformat(entry['deleted_at']).astimezone().strftime('%b %d, %Y · %I:%M %p'))
            restore.button('Restore', key='restore_' + entry['id'], on_click=restore_referral,
                args=(entry['id'],), width='stretch')
    scroll_to_requested_section()
    st.stop()

if not current:
    with st.container(key='empty_workspace'):
        st.title('Start with the referral.', anchor='workspace-start')
        st.write('Attach the referral and supporting notes or reports together. Processing starts automatically.')
        attach_documents()
        with st.expander('Paste referral text or try an example', expanded=True):
            pasted = st.text_area('Referral text', key='pasted')
            buttons = st.columns(2)
            if buttons[0].button('Process pasted text', disabled=not pasted.strip(), icon=':material/description:'):
                cid = store.new_case()
                st.session_state.case_id = cid
                add_upload(store, cid, 'pasted-referral.txt', pasted.encode('utf-8'))
                run_processing(cid)
                st.rerun()
            if buttons[1].button('Open example referral', icon=':material/open_in_new:'):
                cid = store.new_case('Synthetic example')
                st.session_state.case_id = cid
                for path in sorted((ROOT / 'examples/complete').glob('*.txt')):
                    add_upload(store, cid, path.name, path.read_bytes())
                run_processing(cid)
                st.rerun()
        st.caption('Synthetic or properly de-identified pilot documents only. Every referral requires staff review.')
    scroll_to_requested_section()
    st.stop()

documents = store.documents(current)
st.session_state.setdefault('review_started_' + current, time.monotonic())
processing = case['status'] == 'processing'
with st.container(key='case_header'):
    heading, packet, deletion = st.columns([3.5, 1.3, 1.15], vertical_alignment='center')
    with heading:
        st.title(safe_text(case['title']), anchor='referral-header')
        meta = [result.facts.values.get(f) for f in ('patient_dob', 'patient_local_id', 'requested_specialty')] if result else []
        st.caption(safe_text(' · '.join(str(v) for v in meta if v) or 'Referral packet'))
    with packet:
        with st.popover('Add documents', icon=':material/add:', disabled=dirty or processing, width='stretch'):
            attach_documents(current, disabled=dirty or processing)
            with st.expander('Add pasted text'):
                pasted = st.text_area('Referral text', key='pasted', disabled=dirty)
                if st.button('Process pasted text', disabled=dirty or not pasted.strip()):
                    add_upload(store, current, 'pasted-referral.txt', pasted.encode('utf-8'))
                    run_processing(current)
                    st.rerun()
    if deletion.button('Delete referral', key='delete_referral', icon=':material/delete:',
            disabled=dirty or processing, width='stretch',
            help='Move to recoverable Trash. Save or discard edits first; processing must finish.'):
        st.session_state.delete_pending = current
    if st.session_state.get('delete_pending') == current:
        confirm_delete(current)
    reviewed_state = case['approved_revision'] is not None and case['approved_revision'] == case['revision'] and not dirty
    st.caption(('Review saved' if reviewed_state else 'Review needed') + ' · ' + case['status'].replace('_', ' '))
    if dirty:
        st.info('Unsaved changes—save to refresh checks. Save or discard edits before deleting or changing the packet.')
    elif processing:
        st.info('Processing is in progress. Deleting and adding documents are unavailable until it finishes.')

if st.session_state.get('draft_save_error'):
    st.error('Could not save a recovery copy. Keep this window open and save or retry your edit. ' + safe_text(st.session_state.draft_save_error))
if stale_draft:
    st.warning('This referral changed in another window or was reprocessed. Your edits are retained. Compare them with the latest saved referral before applying them.')
    st.table([{'Field': field_label(f), 'Your edit': value,
               'Latest saved': (result.facts.values.get(f) or '') if result else 'Reprocess the latest packet first'}
              for f, value in draft['values'].items() if value != draft['base_values'].get(f, '')])
    st.caption('Applying retains your changed fields, applicability choices and note. Source, identity and dated staff confirmations must be checked again.')
    if st.button('Apply my edits to the latest referral', disabled=not current_checklist or processing):
        replace_draft(current, rebase_draft(draft, case, result), draft_key)
        st.rerun()
    st.button('Discard my pending edits', on_click=discard_draft, args=(draft_key,))

working_drafts = store.working_drafts(current)
other_drafts = [record for record in working_drafts if record['id'] != draft_key]
if other_drafts:
    st.info('Unsaved edits are available on this PC. Open draft recovery to restore them.')
    with st.expander(f'Draft recovery ({len(other_drafts)})'):
        st.caption('Recovery copies are separate from saved results. A copy may also be open in another window. Save or discard current edits before recovering one.')
        for record in other_drafts:
            pending = json.loads(record['payload'])
            st.caption('Recovery copy · ' + datetime.fromisoformat(record['updated']).astimezone().strftime('%b %d, %Y · %I:%M:%S %p'))
            if st.button('Recover draft', key='recover_draft_' + record['id'], disabled=dirty or processing):
                pending['confirmed'] = False
                replace_draft(current, pending, record['id'])
                st.session_state.flash = 'Recovered unsaved edits. Check the sources before saving a reviewed result.'
                st.rerun()
            if st.button('Discard recovery copy', key='discard_recovery_' + record['id']):
                store.delete_working_draft(current, record['id'])
                st.rerun()

raw = CaseReview.model_validate_json(case['raw_result']) if case['raw_result'] else result
usable = result is not None
priority = {'mixed_patient_packet': 0, 'attachment_patient_mismatch': 0, 'attachment_identity': 0,
            'processing_error': 1, 'incomplete_document': 1, 'conflict': 2, 'missing': 4}
required = sorted((i for i in result.issues if i.severity == 'required' and not i.resolved),
                  key=lambda i: priority.get(i.code, 3)) if result else []
informational = [i for i in result.issues if i.severity == 'informational' and not i.resolved] if result else []


def issue_row(issue, key):
    key = hashlib.sha256(issue.model_dump_json().encode()).hexdigest()[:16] + '_' + key
    with st.container(key='issue_row_' + key):
        text, field_action, source_action = st.columns([7, 1.5, 1.5], vertical_alignment='center')
        text.markdown(safe_text(issue.message))
        if issue.field in FIELDS and usable:
            if field_action.button('Review field', key='review_issue_' + key,
                    help='Review ' + field_label(issue.field), width='stretch'):
                focus_field(current, issue.field)
        elif issue.code == 'attachment_identity' and usable:
            if field_action.button('Review identity', key='identity_issue_' + key, width='stretch'):
                st.session_state.scroll_request = ('review-decisions', time.monotonic_ns())
        evidence = issue.evidence or ([c.evidence for c in raw.facts.candidates if c.field == issue.field] if raw else [])
        if evidence and source_action.button('View source', key='issue_source_' + key, width='stretch'):
            open_source(current, issue.field, evidence[0].model_dump())


with st.container(key='attention'):
    st.html('<h2 id="referral-issues" tabindex="-1">Missing information and issues</h2>')
    if result:
        st.caption(f'{len(required)} required · {len(informational)} additional checks · Staff review required')
        if required:
            st.markdown('**Required attention**')
            for index, issue in enumerate(required):
                issue_row(issue, 'required_' + str(index))
        else:
            st.write('Configured required checks satisfied—staff review required.' if current_checklist else 'Historical checklist result. Expanded checks are not assessed.')
            if informational:
                st.caption('Additional checks and unverified applicability remain below.')
        if result.metadata.get('corrections_need_reconfirmation'):
            st.warning('Retained corrections need reconfirmation against this updated packet.')
    if not result:
        st.warning('No current extraction is available. Open Documents and recovery below to check errors and retry processing.')
    if result and not current_checklist:
        st.warning('Expanded checks: Not assessed under the current checklist. The saved review is preserved. Recheck the originals to apply the new fields and requirements.')
        if st.button('Recheck expanded checklist', disabled=(dirty and not stale_draft) or processing):
            run_processing(current)
            st.rerun()
    if current_checklist and not result.metadata.get('specialty_requirements_configured'):
        st.caption('Specialty record requirements are not configured. Explicitly requested records are still checked. Configure office requirements in Setup.')
    warnings = [(doc, page, warning) for doc in documents if doc.status != 'excluded'
                for page in doc.pages for warning in dict.fromkeys(page.warnings)]
    if warnings:
        st.markdown('**Source quality — check the original**')
        for index, (doc, page, warning) in enumerate(warnings):
            with st.container(key='issue_row_quality_' + str(index)):
                message, action = st.columns([8.5, 1.5], vertical_alignment='center')
                message.markdown(safe_text(f'{doc.filename} · Page {page.number}: {warning}'))
                if action.button('View source', key='quality_source_' + str(index), width='stretch'):
                    open_source(current, document_id=doc.document_id, page=page.number)

if informational:
    additional = st.expander(f'Additional information to check ({len(informational)})',
                             key='additional_checks_' + current, on_change='rerun')
    if additional.open:
        with additional:
            st.caption('Additional checks are separate from required issues. Review their applicability to this referral.')
            for index, issue in enumerate(informational):
                issue_row(issue, 'additional_' + str(index))

if usable:
    with st.container(key='details_panel'):
        st.html('<h2 id="referral-details">Referral details</h2>')
        st.session_state.setdefault('group_' + current, 'Patient')
        group = st.segmented_control('Information group', list(GROUP_LABELS), required=True,
            key='group_' + current, label_visibility='collapsed', width='stretch') or 'Patient'
        for section, fields in field_sections(group).items():
            if section:
                st.subheader(section)
            step = 1 if group in ('Clinical', 'Reports') else 2
            for offset in range(0, len(fields), step):
                row_fields = fields[offset:offset + step]
                with st.container(key='details_row_' + section + '_' + str(offset)):
                    columns = st.columns(len(row_fields), gap='large')
                    for field, column in zip(row_fields, columns):
                        with column, st.container(key='field_' + field):
                            st.html('<span class="jump-anchor" id="field-' + field + '" tabindex="-1"></span>')
                            widget_key = f'draft_{draft_key}_{field}'
                            value_col, source_col = st.columns([6, 1], vertical_alignment='center')
                            control = value_col.text_area if field in LONG_FIELDS else value_col.text_input
                            control(field_label(field), value=draft['values'][field], key=widget_key, on_change=update_draft, disabled=not current_checklist or stale_draft,
                                args=(draft_key, 'values', widget_key, field), **({'height': 100} if field in LONG_FIELDS else {}))
                            if source_col.button('Source', key='source_' + field, help='Show evidence for ' + field_label(field), width='stretch'):
                                open_source(current, field)
                            status = result.facts.states.get(field, 'not_found').replace('_', ' ')
                            if draft['values'][field] != (result.facts.values.get(field) or ''):
                                status = 'Unsaved staff correction'
                            value_col.caption(status.capitalize())
    st.html('<span class="jump-anchor" id="review-decisions" tabindex="-1"></span>')
    with st.expander('Review decisions and note', expanded=True):
        na_key = 'draft_' + draft_key + '_na'
        required_fields = set(policy['required_referral_fields'])
        na_fields = [f for f in FIELDS if f not in required_fields]
        st.multiselect('Not applicable — staff decision', na_fields, default=draft['not_applicable'], key=na_key, format_func=field_label,
            on_change=update_draft, args=(draft_key, 'not_applicable', na_key))
        for issue in required:
            if issue.code == 'attachment_identity':
                identity_key = 'draft_' + draft_key + '_identity_' + issue.field
                st.checkbox('I verified patient identity for document ' + issue.field,
                    value=draft['identity'].get(issue.field, False), key=identity_key,
                    on_change=update_draft, args=(draft_key, 'identity', identity_key, issue.field))
        confirm_key, note_key = 'draft_' + draft_key + '_confirmed', 'draft_' + draft_key + '_note'
        st.checkbox('I checked the sources and reconfirmed any retained corrections', value=draft['confirmed'], key=confirm_key,
            on_change=update_draft, args=(draft_key, 'confirmed', confirm_key))
        st.text_area('Review note', value=draft['note'], key=note_key, help='Required for corrections, identity confirmations or applicability decisions.',
            on_change=update_draft, args=(draft_key, 'note', note_key))
        if current_checklist:
            with st.expander('Dated staff confirmations'):
                st.caption('Record what you actually confirmed. These decisions do not change extracted source facts. A review note is required; packet, value or policy changes invalidate the confirmation.')
                checks = [{'check':c,'field':fields[0],'message':c.replace('_',' ').capitalize()} for c,fields in VERIFICATION_FIELDS.items()]
                checks += [{'check':key,'field':'report_inventory','message':'Report: '+record['requirement']['name']}
                           for key,record in result.metadata.get('report_checks',{}).items()]
                verified = result.metadata.get('staff_verifications',{})
                for check in checks:
                    cid = check['check']
                    if cid in verified:
                        st.caption(check['message'] + ': ' + verified[cid]['value'].replace('_',' ') + ' · ' + verified[cid]['confirmed_at'])
                    options = ['', 'required', 'not_required'] if cid == 'authorization_required' else ['', 'present', 'absent'] if cid.startswith('report:') else ['', 'confirmed', 'not_confirmed']
                    key = 'draft_' + draft_key + '_verify_' + cid
                    st.selectbox(check['message'],options,index=options.index(draft['verifications'].get(cid,'')),key=key,format_func=lambda x: x.replace('_',' ').capitalize() if x else 'No new confirmation',
                        on_change=update_draft,args=(draft_key,'verifications',key,cid))
                    if cid.startswith('report:') and draft['verifications'].get(cid) == 'present':
                        doc_key, page_key = key+'_document', key+'_page'
                        doc_options = [None]+[d.document_id for d in documents if d.status=='complete']
                        st.selectbox('Verified report document', doc_options, index=doc_options.index(draft['verification_documents'].get(cid)) if draft['verification_documents'].get(cid) in doc_options else 0,key=doc_key,
                            format_func=lambda x: next((d.filename for d in documents if d.document_id==x),'Choose a document'),
                            on_change=update_draft,args=(draft_key,'verification_documents',doc_key,cid))
                        st.number_input('Verified report page',min_value=1,value=draft['verification_pages'].get(cid,1),step=1,key=page_key,
                            on_change=update_draft,args=(draft_key,'verification_pages',page_key,cid))
    if dirty:
        recovery_copy = next((r for r in working_drafts if r['id'] == draft_key), None)
        st.caption('Unsaved changes · Recovery copy saved on this PC at ' + datetime.fromisoformat(recovery_copy['updated']).astimezone().strftime('%I:%M:%S %p')
                   if recovery_copy else 'Unsaved changes · Recovery copy not saved yet. Keep this window open.')
        st.caption('Recovery copies are not saved referral results. Save changes before exporting or changing the packet. Text is copied after leaving a field or pressing Enter.')
        st.button('Discard unsaved changes', on_click=discard_draft, args=(draft_key,))

    with st.container(key='workbench_actions'):
        status_col, save_col, copy_col, export_col, reviewed_col = st.columns([1.25, 1, 1.25, 1.3, 1.1], vertical_alignment='center')
        status_col.caption('Unsaved changes' if dirty else 'Expanded checks not assessed' if not current_checklist else ('Review saved' if reviewed_state else f'{len(required)} required item{"s" if len(required) != 1 else ""} to resolve' if required else 'Staff review required'))
        saved = save_col.button('Save changes', key='save_changes', width='stretch', disabled=not current_checklist or stale_draft or processing)
        with copy_col.popover('Copy intake summary', icon=':material/content_copy:', disabled=dirty or not current_checklist, width='stretch'):
            st.caption('Last saved information. Use the copy control on the text below.')
            summary = intake_summary(result)
            st.code(summary, language=None, wrap_lines=True)
            st.download_button('Export intake summary', summary, file_name='clear-leaf-intake-summary.txt', mime='text/plain', on_click='ignore')
        export_col.download_button('Export information request', result.draft or 'No required missing-information request identified. Staff review required.',
            file_name='clear-leaf-information-request.txt', mime='text/plain', disabled=dirty or not current_checklist, width='stretch', on_click='ignore')
        reviewed = reviewed_col.button('Save reviewed', key='save_reviewed', type='primary', width='stretch', disabled=not current_checklist or stale_draft or processing)
        if saved or reviewed:
            try:
                if stale_draft:
                    raise ValueError('Your edits are retained. Compare and apply them to the latest referral before saving.')
                corrections = {f: value.strip() or None for f, value in draft['values'].items() if (value.strip() or None) != raw.facts.values.get(f)}
                resolutions = {k:v for k,v in json.loads(case['resolutions']).items() if not k.startswith('not_applicable:')}
                resolutions.update({'not_applicable:' + f: draft['note'] for f in draft['not_applicable']})
                resolutions.update({'attachment_identity:' + key: draft['note'] for key, value in draft['identity'].items() if value})
                effective = result.facts.model_copy(deep=True)
                effective.values.update({f:value.strip() or None for f,value in draft['values'].items()})
                confirmations = dict(resolutions.get('staff_verifications',{}))
                for check,value in draft['verifications'].items():
                    if value:
                        confirmations[check] = make_verification(check,value,draft['note'],effective,documents,policy,
                            draft['verification_documents'].get(check),draft['verification_pages'].get(check,1))
                if confirmations:
                    resolutions['staff_verifications'] = confirmations
                if (corrections or resolutions) and not draft['note'].strip():
                    raise ValueError('Explain your corrections and applicability or identity decisions in the review note.')
                if reviewed and not draft['confirmed']:
                    raise ValueError('Confirm that you checked the source documents before saving a reviewed result.')
                if policy_digest(load_policy()) != policy_digest(policy):
                    raise ValueError('The office checklist changed in another window. Reload and recheck before saving.')
                revised = review(raw.facts, documents, store.prior_referrals(current), corrections, resolutions,policy=policy)
                revised.metadata = {**result.metadata, **revised.metadata, 'staff_reviewed': False, 'corrections_need_reconfirmation': False}
                if reviewed:
                    store.save_review(current, revised, corrections, resolutions, draft['note'] or 'Staff confirmed source review.', revised.draft,
                        time.monotonic() - st.session_state['review_started_' + current], expected_revision=draft['revision'], working_draft_id=draft_key)
                else:
                    store.save_draft(current, revised, corrections, resolutions, draft['note'] or 'Saved extraction without changes.',
                                     expected_revision=draft['revision'], working_draft_id=draft_key)
                st.session_state.review_drafts.pop(draft_key, None)
                st.session_state.active_drafts.pop(current, None)
                st.session_state.pop('draft_save_error', None)
                st.session_state.flash = 'Review saved.' if reviewed else 'Changes saved.'
                st.rerun()
            except ValueError as exc:
                st.error(safe_text(exc))


recovery = st.expander(f'Documents and recovery ({len(documents)})', key='recovery_' + current, on_change='rerun')
if recovery.open:
    with recovery:
        if dirty:
            st.info('Save or discard your edits before adding, excluding, restoring or reprocessing documents.')
        for doc in documents:
            st.text(f'{doc.filename} · {doc.status} · {len(doc.pages)} pages')
            if doc.error:
                st.error(safe_text(doc.error))
            st.download_button('Download original', (DATA / doc.original_path).read_bytes,
                file_name=doc.filename, key='original_' + doc.document_id, on_click='ignore')
            reason = st.text_input('Reason to exclude or restore', key='exclusion_' + doc.document_id)
            if st.button('Restore document' if doc.status == 'excluded' else 'Exclude document', key='exclude_' + doc.document_id, disabled=dirty or processing):
                try:
                    store.set_document_excluded(current, doc.document_id, doc.status != 'excluded', reason)
                    run_processing(current)
                    st.rerun()
                except ValueError as exc:
                    st.error(safe_text(exc))
        if st.button('Retry processing', disabled=(dirty and not stale_draft) or processing):
            run_processing(current)
            st.rerun()

if usable:
    history = st.expander('Review history', key='history_' + current, on_change='rerun')
    if history.open:
        with history:
            for event in store.events(current):
                st.caption(event['at'] + ' · ' + event['kind'])
                if event['kind'] in ('staff_review', 'draft_saved'):
                    st.json(json.loads(event['payload']))
    details = st.expander('Processing details', key='processing_details_' + current, on_change='rerun')
    if details.open:
        with details:
            st.json(result.metadata)

source = st.expander('Source documents', key='source_open_' + current, on_change='rerun')
if source.open:
    with source, st.container(key='source_panel'):
        render_source(documents, raw, current, case['revision'])
        return_field = st.session_state.get('evidence_' + current)
        if return_field in FIELDS and usable:
            st.button('Return to ' + field_label(return_field), key='return_to_field',
                      on_click=focus_field, args=(current, return_field))
        st.markdown('[Back to missing information and issues](#referral-issues)')
else:
    # Keep evidence controls when their lazy expander is temporarily unmounted.
    for key in list(st.session_state):
        if (key == 'evidence_' + current or key == 'source_tabs_' + current
                or key.startswith(('source_' + current + '_', 'passage_' + current + '_'))) and not key.endswith('_original'):
            st.session_state[key] = st.session_state[key]
scroll_to_requested_section()
st.caption('Clear Leaf · Local referral review · Synthetic / de-identified pilot · Reviewed does not mean complete')
