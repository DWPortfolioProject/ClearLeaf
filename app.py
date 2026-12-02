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
from referral_bot.service import add_upload, process, diagnostics, change_date_order, confirm_attachment_identity
from referral_bot.models import CaseReview, Candidate, Evidence, FIELDS, GROUPS, SCHEMA_VERSION, unassessed_fields
from referral_bot.rules import review, intake_summary, load_policy
from referral_bot.policy import policy_digest
from referral_bot.completeness import make_verification, VERIFICATION_FIELDS
from referral_bot.intake_bundle import assessment_current
from referral_bot.checklist_ui import render_office_checklist
from referral_bot.workspace_ui import (ProcessingProgress, ObservedOllama, recent_call_times,
                                      saved_progress, progress_html, copy_button_html, plain_error)
from referral_bot.next_steps import plan as next_step_plan, request_text, title as issue_title, item_key
from referral_bot.workbench import (GROUP_LABELS, LONG_FIELDS, field_label, group_for,
                                    make_draft, draft_changed, apply_draft_change, queue_status, source_text,
                                    rebase_draft, field_sections, referral_details_text)

ROOT = Path(__file__).resolve().parent
ACTIVE_MODEL = os.environ.get('REFERRAL_MODEL', MODEL)
MODEL_LABEL = 'Revised QLoRA Qwen3 8B' if ACTIVE_MODEL == REFINED_MODEL else 'Qwen3 8B'
DATA = Path(os.environ.get('REFERRAL_DATA_DIR', ROOT / 'data'))
st.set_page_config(page_title='Clear Leaf', page_icon=str(ROOT / 'assets/clear-leaf-mark.png'),
                   layout='wide', initial_sidebar_state='expanded')
st.html(ROOT / 'assets/workbench.css')


def safe_text(value):
    return re.sub(r'([\\`*_{}\[\]()#+.!|<>-])', r'\\\1', str(value))


# How each field's state reads on screen: (tone, words). "check" is the only tone that stands out.
FIELD_STATES = {
    'found': ('ok', '✓ Found'), 'explicitly_none': ('ok', '✓ Stated as none'),
    'not_found': ('quiet', 'Not found in the documents'), 'not_applicable': ('quiet', 'Marked not applicable'),
    'not_assessed': ('quiet', 'Not checked yet'),
    'unverified': ('check', '⚠ Check this: a value was read but could not be confirmed'),
    'conflicting': ('check', '⚠ Check this: two different values were found'),
    'report_absent': ('check', '⚠ Mentioned, but the report was not supplied'),
    'unreadable': ('check', '⚠ A document could not be read'),
}


def plural(count, noun):
    return f'{count} {noun}' + ('' if count == 1 else 's')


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
    st.session_state.scroll_request = ('referral-header' if case_id else 'processing-status', time.monotonic_ns())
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


def show_processing_progress(data):
    with processing_slot.container():
        st.html('<span id="processing-status" class="jump-anchor" tabindex="-1"></span>')
        st.iframe(progress_html(data),height=110,tab_index=-1)


def new_processing_progress():
    tracker=ProcessingProgress(show_processing_progress,recent_call_times(store,ACTIVE_MODEL))
    tracker.publish()
    st.session_state.scroll_request=('processing-status',time.monotonic_ns())
    scroll_to_requested_section()
    return tracker


def run_processing(case_id, tracker=None):
    tracker=tracker or new_processing_progress()
    client=None
    try:
        client=ObservedOllama(tracker,model=ACTIVE_MODEL)
        tracker.plan([d for d in store.documents(case_id) if d.status!='excluded'],client.chunk_chars)
        freed=client.free_graphics_card() if engine=='ollama' else []
        result=process(store,case_id,engine,client=client,progress=tracker.service_message)
        tracker.finish()
        share=(result.metadata.get('graphics_card') or {}).get('model_share_on_card')
        if freed: st.toast('Freed the graphics card first by unloading: '+', '.join(freed))
        if share is not None and share<.99:
            st.warning(f'Only {round(share*100)}% of the AI model fitted on the graphics card, so this run was slow. Close other programs that use the graphics card, then process again.')
    except Exception as exc:
        tracker.finish(exc)
        st.error(safe_text(exc))
    finally:
        if client is not None:client.session.close()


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
    tracker=new_processing_progress()
    for index,upload in enumerate(uploads):
        tracker.reading(upload.name,index,len(uploads))
        try:
            changed |= add_upload(store, cid, upload.name, upload.getvalue())
        except (ValueError, OSError) as exc:
            st.error(safe_text(f'{upload.name}: {exc}'))
    st.session_state.last_upload = upload_key
    if changed:
        run_processing(cid,tracker)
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
        if raw:
            for item in raw.facts.rejected_candidates:
                candidate=Candidate.model_validate(item['candidate'])
                if candidate.field==field and candidate.evidence.document_id in active_by_id and not any(c.evidence==candidate.evidence for c in candidates):
                    candidates.append(candidate)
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
        if raw and any(Evidence.model_validate(item['candidate']['evidence'])==on_page for item in raw.facts.rejected_candidates):
            st.warning('This passage contains a withheld reading. Check the original before entering a correction; highlighted OCR is not a verified fact.')
    else:
        st.caption('No extracted evidence for this field on the displayed page. Inspect the source before adding a value.')
    for warning in page.warnings:
        st.warning(safe_text(warning))
    source_tab, original_tab = st.tabs(['Source text', 'Original document'],
        key='source_tabs_' + case_id, on_change='rerun')
    with source_tab:
        full = st.checkbox('Show full page', value=not bool(on_page), key=prefix + '_full')
        st.html(source_text(page, on_page, full))
        st.caption('Highlighted text locates the source passage. OCR text may contain recognition errors.')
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


store = initialize(str(DATA), 5)  # raise this number whenever Store gains a method, so a running app rebuilds it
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
try:
    current_checklist = assessment_current(result,policy_digest(policy))
except (ValueError,OSError) as exc:
    current_checklist = False
    st.error(str(exc))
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
                # The queue is grouped by what each referral needs, so it reads as a few short lists.
                filenames = store.first_filenames()
                today = datetime.now().astimezone().date()
                groups = {'To do': [], 'Waiting on the referrer': [], 'Could not be read': [], 'Reviewed': []}
                for entry in ([] if st.session_state.queue_mode == 'trash' else filtered[:50]):
                    status = 'Unsaved changes' if st.session_state.dirty_cases.get(entry['id']) else 'Recoverable edits' if entry['id'] in recoverable_cases else queue_status(entry)
                    group = ('Reviewed' if status == 'Reviewed' else 'Waiting on the referrer' if status == 'Waiting on referrer'
                             else 'Could not be read' if status in ('Processing failed', 'Processing interrupted', 'Not processed', 'Waiting to process') else 'To do')
                    groups[group].append((entry, status))
                for group, entries in groups.items():
                    if not entries: continue
                    # The heading is drawn by the stylesheet on this keyed container. An extra unkeyed
                    # element here makes Streamlit lose the Trash click, so none is added.
                    box = st.container(key='queue_group_' + group.split()[0].lower())
                    for entry, status in entries:
                        # A referral with no patient name yet is named by its file; the time tells apart repeats.
                        name = entry['title']
                        if name in ('Untitled referral', 'Identity unresolved') and filenames.get(entry['id']):
                            name = filenames[entry['id']]
                        when = datetime.fromisoformat(entry['updated']).astimezone()
                        changed = when.strftime('%I:%M %p').lstrip('0') if when.date() == today else when.strftime('%d %b').lstrip('0')
                        label = '**' + safe_text(name if len(name) <= 34 else name[:31] + '…') + '**  \n' + status + ' · ' + changed
                        with box:
                            st.button(label, key='case_' + entry['id'], on_click=select_case,
                                args=(entry['id'],), type='primary' if entry['id'] == current else 'secondary', width='stretch')
                if not filtered:
                    st.caption('No matching referrals.' if cases else 'Attach a referral to get started.')
                if len(filtered) > 50:
                    st.caption('Showing 50 newest matches. Search to find an older referral.')
            with st.expander('Local setup and diagnostics', expanded=st.session_state.get('show_setup', False)):
                st.caption(MODEL_LABEL + (' · thinking enabled' if os.environ.get('REFERRAL_THINKING', '0' if ACTIVE_MODEL == REFINED_MODEL else '1') == '1' else ' · thinking off') + (' · experimental' if ACTIVE_MODEL == REFINED_MODEL else '') + ' · local inference')
                engine_name = st.radio('How documents are read', ['AI and rules (recommended)', 'Rules only, no AI'],
                    help='"Rules only" is faster and reads labelled forms, but leaves anything written in sentences for you to fill in.')
                if st.button('Check local setup'):
                    st.json(diagnostics(DATA))
            st.caption('Local processing · Staff review required')
engine = 'baseline' if engine_name == 'Rules only, no AI' else 'ollama'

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
processing_slot=st.empty()
if st.session_state.queue_mode!='trash':
    show_processing_progress(saved_progress(store,case))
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
        # A referral with no patient name yet is headed by its file name, as it is in the queue.
        heading_name = case['title']
        if heading_name in ('Untitled referral', 'Identity unresolved') and documents:
            heading_name = documents[0].filename
        st.title(safe_text(heading_name), anchor='referral-header')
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
    st.caption(('Review saved' if reviewed_state else 'Review needed') + ' · ' + queue_status(case).lower())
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
if result and not current_checklist:
    # Say why the case is read-only and put the way out where staff are looking.
    with st.container(key='update_notice'):
        notice, action = st.columns([5, 1.6], vertical_alignment='center')
        notice.markdown('**This referral needs updating before you can edit or save it.** It was read before the app or the office '
                        'checklist last changed. Updating reads the documents again and takes about a minute. What you see below is the earlier reading.')
        if action.button('Update this referral', key='update_case', type='primary', width='stretch',
                         disabled=(dirty and not stale_draft) or processing):
            run_processing(current)
            st.rerun()
if result and result.metadata.get('supporting_documents_only'):
    st.warning('Supporting report received — referral request needed')
    st.caption('None of the uploaded files is a referral letter or form. Patient details and clinical information read from them '
               'are shown below; each report\'s own details (requesting clinician, facility, prescriber) are under '
               '"Report details" in the Documents panel. Upload the referral request to complete the case.')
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


def found_in(evidence):
    names = {d.document_id: d.filename for d in documents}
    places = list(dict.fromkeys(f'{names.get(e.document_id, "document")} p.{e.page} line {e.line}' for e in evidence))
    return ('Found in ' + str(len(places)) + ' places: ' if len(places) > 1 else 'Found in ') + '; '.join(places)


def render_next_step():
    """One verdict, the items to ask the referrer for, the items staff can settle, and two actions."""
    steps = next_step_plan(result)
    revision = str(case['revision'])
    with st.container(key='next_step_card'):
        st.html('<h2 id="next-step" tabindex="-1">' + escape(steps['headline']) + '</h2>')
        # How far along this referral is, counted against the office's required details.
        needed = [] if result.metadata.get('supporting_documents_only') else list(policy['required_referral_fields'])
        if needed:
            have = sum(1 for f in needed if result.facts.values.get(f))
            st.progress(have / len(needed), text=f'{have} of {len(needed)} required details found')
        last = store.latest_next_step(current)
        if last:
            when = datetime.fromisoformat(last['at']).astimezone().strftime('%b %d, %Y · %I:%M %p')
            st.caption(('Information requested from ' + (last.get('recipient') or 'the referrer') if last['decision'] == 'request'
                        else 'Staff chose to proceed') + f' · {plural(len(last["items"]), "open item")} · {when}')
        chosen = []
        if steps['ask']:
            st.markdown('**Ask the referrer for**')
            for index, issue in enumerate(steps['ask']):
                with st.container(key=f'next_ask_{index}'):
                    tick, text, action = st.columns([0.5, 8, 1.6], vertical_alignment='top')
                    if tick.checkbox('Include', value=True, key=f'ask_{current}_{revision}_{index}_{item_key(issue)}', label_visibility='collapsed'):
                        chosen.append(issue)
                    text.markdown('**' + safe_text(issue_title(issue)) + '**')
                    text.caption(safe_text(issue.message))
                    if issue.evidence:
                        text.caption(safe_text(found_in(issue.evidence)))
                    evidence = issue.evidence or [c.evidence for c in raw.facts.candidates if c.field == issue.field]
                    if evidence and action.button('View source', key=f'next_ask_source_{index}', width='stretch'):
                        open_source(current, issue.field if issue.field in FIELDS else None, evidence[0].model_dump())
        if steps['here']:
            st.markdown('**You can resolve here** — no need to contact the referrer')
            for index, issue in enumerate(steps['here']):
                with st.container(key=f'next_here_{index}'):
                    text, action = st.columns([8.5, 2.6], vertical_alignment='center')
                    text.markdown('**' + safe_text(issue_title(issue)) + '**')
                    text.caption(safe_text(issue.message))
                    if issue.evidence:
                        text.caption(safe_text(found_in(issue.evidence)))
                    if text.checkbox('Ask the referrer instead', key=f'here_{current}_{revision}_{index}_{item_key(issue)}'):
                        chosen.append(issue)
                    document_ids = list(dict.fromkeys(e.document_id for e in issue.evidence))
                    if issue.code == 'date_ambiguous' and document_ids:
                        day, month = action.columns(2)
                        for column, order, label in ((day, 'DMY', 'Day/Month'), (month, 'MDY', 'Month/Day')):
                            if column.button(label, key=f'next_date_{order}_{index}', width='stretch',
                                             disabled=dirty or processing, help='Read numeric dates in this document as ' + label.lower()):
                                try:
                                    # One choice settles the date wherever it appears; each change bumps the revision.
                                    for document_id in document_ids:
                                        change_date_order(store, current, document_id, order, expected_revision=store.get(current)['revision'])
                                    st.session_state.flash = 'Dates read as ' + label.lower() + '. No model call was made.'
                                    st.rerun()
                                except ValueError as exc:
                                    st.error(safe_text(exc))
                    elif issue.code == 'attachment_identity':
                        patient = result.facts.values.get('patient_name')
                        if action.button('Confirm patient', key=f'next_identity_{index}', width='stretch', type='primary',
                                         disabled=dirty or processing,
                                         help='Confirm this document belongs to ' + (patient or 'this patient')
                                              + '. Its clinical details are then filled in. Check the name and date of birth against the original first.'):
                            try:
                                confirm_attachment_identity(store, current, issue.field, expected_revision=case['revision'])
                                st.session_state.flash = 'Patient confirmed. Clinical details from this document are now filled in.'
                                st.rerun()
                            except ValueError as exc:
                                st.error(safe_text(exc))
                    elif issue.field in FIELDS and action.button('Review field', key=f'next_here_field_{index}', width='stretch'):
                        focus_field(current, issue.field)
                    elif issue.evidence and action.button('View source', key=f'next_here_source_{index}', width='stretch'):
                        open_source(current, evidence=issue.evidence[0].model_dump())
        open_items = [item_key(i) for i in steps['ask'] + steps['here']]
        referrer = steps['referrer'] or 'the referrer'
        go, ask = st.columns(2)
        # One filled button on the page: "Request" when something must be asked for, otherwise "Save reviewed" below.
        if go.button('Proceed without asking' if open_items else 'Proceed with this referral', key='next_continue', width='stretch', disabled=processing,
                     help='Record that you are proceeding with this referral' + (' with the open items noted.' if open_items else '.')):
            store.record_next_step(current, 'continue', open_items)
            st.session_state.flash = 'Recorded: proceeding with this referral' + (f' ({plural(len(open_items), "open item")} noted).' if open_items else '.')
            st.session_state.scroll_request = ('referral-details', time.monotonic_ns())
            st.rerun()
        if ask.button(f'Request missing info from {referrer}', key='next_request', width='stretch', disabled=processing or not chosen,
                      type='primary' if steps['verdict'] == 'ask' else 'secondary',
                      help='Prepare a request for the ticked items. Nothing is sent automatically.'):
            text = request_text(result, chosen)
            store.record_next_step(current, 'request', [item_key(i) for i in chosen], steps['referrer'], text)
            st.rerun()
        if last and last['decision'] == 'request' and last.get('request'):
            st.markdown('**Request for ' + safe_text(last.get('recipient') or 'the referrer') + '** · copy it into your email or fax. Nothing was sent.')
            st.text_area('Request text', last['request'], height=220, key=f'next_request_text_{current}_{last["at"]}', label_visibility='collapsed')
            copy_col, download_col = st.columns(2)
            with copy_col:
                st.iframe(copy_button_html(last['request'], label='Copy request', done='Request copied.',
                                           aria='Copy the information request'), height=96)
            download_col.download_button('Download request', last['request'], file_name='clear-leaf-information-request.txt',
                                         key='next_request_download', width='stretch', on_click='ignore')


if result and usable:
    render_next_step()

with st.container(key='attention'):
    st.html('<h2 id="referral-issues" tabindex="-1">Checks on this referral</h2>')
    if result:
        needs = [field_label(f)+': '+result.facts.values[f] for f in ('preferred_language','interpreter_needed') if result.facts.values.get(f)]
        if needs:
            st.write('Documented communication needs · '+' · '.join(needs))
        # The items that must be resolved are listed once, in the summary above; they are not repeated here.
        if required:
            st.write(f'{plural(len(required), "item")} to resolve {"is" if len(required) == 1 else "are"} listed in the summary above.')
        else:
            st.write('Nothing required is missing. A staff review is still needed.' if current_checklist else 'These checks are from the earlier reading. Update this referral to bring them up to date.')
        if informational:
            st.caption(f'{plural(len(informational), "other thing")} to check {"is" if len(informational) == 1 else "are"} listed below.')
        if result.metadata.get('corrections_need_reconfirmation'):
            st.warning('Retained corrections need reconfirmation against this updated packet.')
    if not result:
        # The worst moment in the app: say what happened in plain words and put the way forward right here.
        problem = store.latest_job_error(current)
        st.warning(('This referral could not be read. ' + plain_error(problem)) if case['status'] in ('processing_failed', 'interrupted')
                   else 'This referral has not been read yet.')
        st.write('Your documents are safe. Try again; if it keeps failing, open "Local setup and diagnostics" on the left, choose "Rules only, no AI", and try once more.')
        if st.button('Try again', key='retry_reading', type='primary', disabled=(dirty and not stale_draft) or processing):
            run_processing(current)
            st.rerun()
        if problem:
            with st.expander('Technical details (for support)'):
                st.code(problem, language=None, wrap_lines=True)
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
        detail_heading,detail_copy=st.columns([3,1.4],vertical_alignment='center')
        detail_heading.html('<h2 id="referral-details">Referral details</h2>')
        copy_disabled=dirty or not current_checklist or stale_draft or processing
        with detail_copy:
            st.iframe(copy_button_html(referral_details_text(result,documents,case['updated']) if not copy_disabled else '',copy_disabled),height=96)
        st.caption('Save changes before copying referral details.' if dirty else 'Update this referral before copying its details.' if copy_disabled else 'Copies all populated saved details across every group.')
        st.session_state.setdefault('group_' + current, 'Patient')
        group = st.segmented_control('Information group', list(GROUP_LABELS), required=True,
            key='group_' + current, label_visibility='collapsed', width='stretch') or 'Patient'
        if group=='Reports' and result.metadata.get('report_checks'):
            with st.expander('Required report evidence'):
                for report_key,check in result.metadata['report_checks'].items():
                    requirement=check['requirement']
                    criteria=[]
                    if requirement.get('require_final'): criteria.append('final report required')
                    if requirement.get('max_age_days'): criteria.append('investigation within '+str(requirement['max_age_days'])+' days')
                    st.write(requirement['name']+(' · '+', '.join(criteria) if criteria else ' · Supplied-content check')+(' · Satisfied' if check['satisfied'] else ' · Unresolved'))
                    if not check.get('matches'):
                        st.caption('No recognizable supplied report content. A mention or cover-sheet claim is insufficient.')
                    for index,row in enumerate(check.get('matches',[])):
                        st.caption(f"Status: {row['status']} · Patient matched: {'yes' if row['patient_matched'] else 'unverified'} · Content: {'present' if row['content_present'] else 'unverified'}")
                        st.caption(f"Study/specimen date: {row.get('study_date') or 'unverified'} · Issue date: {row.get('issue_date') or 'unverified'}"+(' · Finality confirmed by staff' if row.get('final_confirmed') else ''))
                        for warning in row.get('warnings',[]): st.caption(warning)
                        if st.button('View report source',key=f'report_source_{report_key}_{index}'):
                            open_source(current,'report_inventory',row['evidence'])
        # Fields with a value or something to check come first; the rest fold away so the page is not
        # mostly empty boxes. A field that staff are sent to (an issue, or back from its source) is never folded.
        flagged = {i.field for i in result.issues if not i.resolved} | {st.session_state.get('evidence_' + current)}
        source_lines = {}
        for candidate in (raw.facts.candidates if raw else []):
            source_lines.setdefault(candidate.field, []).append(candidate.evidence)
        def worth_showing(field):
            return bool(draft['values'][field]) or field in flagged or result.facts.states.get(field, 'not_found') not in ('not_found', 'not_assessed')
        def field_rows(fields, prefix):
            step = 1 if group in ('Clinical', 'Reports') else 2
            for offset in range(0, len(fields), step):
                yield fields[offset:offset + step], prefix + str(offset)
        for section, all_fields in field_sections(group).items():
            if section:
                st.subheader(section, anchor=False)
            # In a checking task an empty field is information ("the referral did not say"), so every
            # field stays in view. Only the insurance and authorisation groups fold when nothing was found.
            present = [f for f in all_fields if worth_showing(f)] if section in ('Coverage', 'Authorization') else list(all_fields)
            absent = [f for f in all_fields if f not in present]
            if not present:
                st.caption('Nothing was found for this section.')
            for prefix, fields in (('', present), ('absent_', absent)):
              if not fields: continue
              holder = st.expander(f'Not found in the documents ({len(fields)}) — open to fill in by hand', key=f'absent_{current}_{group}_{section}') if prefix else st.container()
              for row_fields, row_key in field_rows(fields, prefix):
                with holder, st.container(key='details_row_' + section + '_' + row_key):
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
                            # A field that needs a look stands out with an icon, words and colour; the rest stay quiet.
                            state = result.facts.states.get(field, 'not_found')
                            tone, words = FIELD_STATES.get(state, ('quiet', state.replace('_', ' ').capitalize()))
                            if state == 'not_found' and field in policy['required_referral_fields'] and not result.metadata.get('supporting_documents_only'):
                                tone, words = 'check', '⚠ Missing: needed for this referral'
                            if draft['values'][field] != (result.facts.values.get(field) or ''):
                                tone, words = 'edit', '✎ Your change, not saved yet'
                            value_col.html('<div class="field-state state-' + tone + '">' + escape(words) + '</div>')
                            # Where the value came from, shown with the value so nobody has to scroll to check it.
                            cited = source_lines.get(field, [])
                            if not (cited and draft['values'][field]):
                                # Always the same number of elements per field, so the page structure never shifts.
                                value_col.html('<div class="field-source none"></div>')
                            else:
                                quote = ' '.join(cited[0].quote.split())
                                value_col.html('<div class="field-source">In the document, page ' + str(cited[0].page) + ', line ' + str(cited[0].line) + ': “'
                                               + escape(quote if len(quote) <= 170 else quote[:167] + '…') + '”'
                                               + (' <span>and ' + plural(len(cited) - 1, 'other place') + '</span>' if len(cited) > 1 else '') + '</div>')
                            for warning in result.metadata.get('field_source_warnings',{}).get(field,[]):
                                value_col.caption('Check original · '+'; '.join(warning['messages']))
                            if field in result.metadata.get('currentness',{}):
                                info=result.metadata['currentness'][field]
                                value_col.caption(info['state'].replace('_',' ').capitalize()+(' · List review date: '+info['documented_review_date'] if info.get('documented_review_date') else '')+(' · Staff confirmation: '+info['staff_confirmed_at'] if info.get('staff_confirmed_at') else ''))
                            entries=[entry for entry in result.metadata.get('medication_entries',[]) if entry['field']==field]
                            if entries:
                                with st.expander('Documented medication entries ('+str(len(entries))+')'):
                                    st.caption('Source entries retain historical/change wording. They do not establish a reconciled current list.')
                                    for entry_index,entry in enumerate(entries):
                                        st.write(entry['value'])
                                        if st.button('View entry source',key=f'medication_source_{field}_{entry_index}'):
                                            open_source(current,field,entry['evidence'])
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
                        if result.metadata.get('report_checks',{}).get(cid,{}).get('requirement',{}).get('require_final'):
                            final_key=key+'_final'
                            st.checkbox('I verified that this report is final',value=draft['verification_finals'].get(cid,False),key=final_key,
                                on_change=update_draft,args=(draft_key,'verification_finals',final_key,cid))
    if dirty:
        recovery_copy = next((r for r in working_drafts if r['id'] == draft_key), None)
        st.caption('Unsaved changes · Recovery copy saved on this PC at ' + datetime.fromisoformat(recovery_copy['updated']).astimezone().strftime('%I:%M:%S %p')
                   if recovery_copy else 'Unsaved changes · Recovery copy not saved yet. Keep this window open.')
        st.caption('Recovery copies are not saved referral results. Save changes before exporting or changing the packet. Text is copied after leaving a field or pressing Enter.')
        st.button('Discard unsaved changes', on_click=discard_draft, args=(draft_key,))

    with st.container(key='workbench_actions'):
        status_col, save_col, copy_col, export_col, reviewed_col = st.columns([1.25, 1, 1.25, 1.3, 1.1], vertical_alignment='center')
        status_col.caption('Unsaved changes' if dirty else 'Update this referral to edit or save' if not current_checklist else ('Review saved' if reviewed_state else f'{len(required)} required item{"s" if len(required) != 1 else ""} to resolve' if required else 'Staff review required'))
        saved = save_col.button('Save changes', key='save_changes', width='stretch', disabled=not current_checklist or stale_draft or processing)
        with copy_col.popover('Copy intake summary', icon=':material/content_copy:', disabled=dirty or not current_checklist, width='stretch'):
            st.caption('Last saved information. Use the copy control on the text below.')
            summary = intake_summary(result)
            st.code(summary, language=None, wrap_lines=True)
            st.download_button('Export intake summary', summary, file_name='clear-leaf-intake-summary.txt', mime='text/plain', on_click='ignore')
        export_col.download_button('Export information request', result.draft or 'No required missing-information request identified. Staff review required.',
            file_name='clear-leaf-information-request.txt', mime='text/plain', disabled=dirty or not current_checklist, width='stretch', on_click='ignore')
        reviewed = reviewed_col.button('Save reviewed', key='save_reviewed', width='stretch',
            type='secondary' if next_step_plan(result)['verdict'] == 'ask' else 'primary', disabled=not current_checklist or stale_draft or processing)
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
                            draft['verification_documents'].get(check),draft['verification_pages'].get(check,1),final=draft['verification_finals'].get(check,False))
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
                st.session_state.flash = ('Review saved. This referral is now listed under Reviewed; nothing was sent to anyone.' if reviewed
                                          else 'Changes saved. The review is not finished until you choose Save reviewed.')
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
            order=st.selectbox('Numeric date order for '+doc.filename, [None,'auto','DMY','MDY'],
                index=[None,'auto','DMY','MDY'].index(doc.date_order),key='date_order_'+doc.document_id+'_'+str(case['revision']),
                format_func=lambda value: {None:'Use office setting','auto':'Ask when ambiguous','DMY':'Day / month / year','MDY':'Month / day / year'}[value],
                disabled=dirty or processing or doc.status=='excluded')
            if st.button('Apply date order',key='apply_date_order_'+doc.document_id,
                         disabled=dirty or processing or doc.status=='excluded' or order==doc.date_order):
                try:
                    change_date_order(store,current,doc.document_id,order,expected_revision=case['revision'])
                    st.session_state.flash='Dates checked again. Reconfirm staff decisions before saving. No model call was made.'
                    st.rerun()
                except ValueError as exc:
                    st.error(safe_text(exc))
            if result:
                document_details=result.facts.document_details.get(doc.document_id,{})
                if document_details.get('facts'):
                    with st.expander('Report details · '+doc.filename):
                        for number,item in enumerate(document_details['facts']):
                            text_col,source_col=st.columns([6,1],vertical_alignment='center')
                            text_col.write(item['key'].replace('_',' ').capitalize()+': '+item['value'])
                            assessment=item.get('date_assessment')
                            if assessment: text_col.caption(assessment['iso'] or assessment['status']+' — choose the date order or check the source')
                            if source_col.button('Source',key=f'document_detail_{doc.document_id}_{number}'):
                                open_source(current,evidence=item['evidence'])
                withheld=[item for item in result.facts.rejected_candidates if item['candidate']['evidence']['document_id']==doc.document_id]
                if withheld:
                    with st.expander('Withheld candidates · '+doc.filename):
                        seen=set()
                        for number,item in enumerate(withheld):
                            c=item['candidate']; signature=(c['field'],c['value'],str(c['evidence']),item['reason'])
                            if signature in seen: continue
                            seen.add(signature)
                            st.write(field_label(c['field'])+': '+c['value'])
                            st.caption(item['reason'])
                            if st.button('View source',key=f'withheld_{doc.document_id}_{number}'):
                                open_source(current,evidence=c['evidence'])
            coverage=result.metadata.get('extraction_coverage',{}).get(doc.document_id) if result else None
            if coverage is not None:
                st.caption('Extraction coverage: '+str(len(coverage))+' pages · '+str(sum(coverage.values()))+' source lines processed')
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
