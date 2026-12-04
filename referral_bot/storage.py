import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .models import Document, CaseReview

def now():
    return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / 'documents').mkdir(exist_ok=True)
        database = self.root / 'referrals.sqlite3'
        if database.exists():
            with sqlite3.connect(database) as old:
                version = old.execute('PRAGMA user_version').fetchone()[0]
                if version < 2:
                    import zipfile
                    snapshot = self.root / 'before-v2.sqlite3'
                    with sqlite3.connect(snapshot) as saved:
                        old.backup(saved)
                    saved.close()
                    backup_path = self.root / 'before-v2-backup.zip'
                    if backup_path.exists():
                        backup_path = self.root / ('before-v2-backup-' + uuid.uuid4().hex + '.zip')
                    with zipfile.ZipFile(backup_path, 'x', zipfile.ZIP_DEFLATED) as archive:
                        archive.write(snapshot, 'referrals.sqlite3')
                        manifest = {'referrals.sqlite3': hashlib.sha256(snapshot.read_bytes()).hexdigest()}
                        for original in (self.root / 'documents').glob('*'):
                            if original.is_file():
                                archive.write(original, 'documents/' + original.name)
                                manifest['documents/' + original.name] = hashlib.sha256(original.read_bytes()).hexdigest()
                        archive.writestr('manifest.json', json.dumps(manifest))
                    snapshot.unlink()
        with self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, title TEXT NOT NULL, created TEXT, updated TEXT,
                status TEXT NOT NULL DEFAULT 'new', result TEXT, raw_result TEXT, corrections TEXT NOT NULL DEFAULT '{}',
                resolutions TEXT NOT NULL DEFAULT '{}', revision INTEGER NOT NULL DEFAULT 0, approved_revision INTEGER);
            CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id),
                hash TEXT NOT NULL, payload TEXT NOT NULL, UNIQUE(case_id,hash));
            CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id),
                status TEXT NOT NULL, started TEXT, finished TEXT, error TEXT, metadata TEXT);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id),
                at TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id),
                role TEXT NOT NULL, content TEXT NOT NULL, at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS extraction_cache(cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS working_drafts(id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id),
                updated TEXT NOT NULL, payload TEXT NOT NULL);
            ''')
            db.execute('BEGIN IMMEDIATE')
            columns = {row[1] for row in db.execute('PRAGMA table_info(jobs)')}
            if 'revision' not in columns:
                db.execute('ALTER TABLE jobs ADD COLUMN revision INTEGER')
            if db.execute('PRAGMA user_version').fetchone()[0] < 2:
                db.execute("UPDATE cases SET status='needs_reprocessing', approved_revision=NULL WHERE result IS NOT NULL")
                db.execute('PRAGMA user_version=2')
            if 'deleted_at' not in {row[1] for row in db.execute('PRAGMA table_info(cases)')}:
                db.execute('ALTER TABLE cases ADD COLUMN deleted_at TEXT')
            if db.execute('PRAGMA user_version').fetchone()[0] < 3:
                db.execute('PRAGMA user_version=3')
            if db.execute('PRAGMA user_version').fetchone()[0] < 4:
                db.execute('PRAGMA user_version=4')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.root / 'referrals.sqlite3', timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA journal_mode=WAL')
        try:
            with db:
                yield db
        finally:
            db.close()

    def new_case(self, title='Untitled referral'):
        case_id = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('INSERT INTO cases(id,title,created,updated) VALUES(?,?,?,?)', (case_id, title, now(), now()))
        return case_id

    def first_filenames(self):
        """The first document's file name for each case, to name a referral that has no patient name yet."""
        with self.connect() as db:
            return {row[0]: row[1] for row in db.execute(
                "SELECT case_id, json_extract(payload,'$.filename') FROM documents WHERE rowid IN (SELECT MIN(rowid) FROM documents GROUP BY case_id)")}

    def latest_job_error(self, case_id):
        with self.connect() as db:
            row = db.execute('SELECT error FROM jobs WHERE case_id=? ORDER BY started DESC LIMIT 1', (case_id,)).fetchone()
        return row[0] if row else None

    def list_cases(self, trashed=False):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT id,title,status,updated,revision,approved_revision,deleted_at FROM cases WHERE (deleted_at IS NOT NULL)=? ORDER BY updated DESC', (bool(trashed),))]

    def _require_active(self, db, case_id):
        # Serialize the state check with the write so another window cannot trash in between.
        if not db.in_transaction:
            db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT status,deleted_at,revision FROM cases WHERE id=?', (case_id,)).fetchone()
        if row is None:
            raise ValueError('Case does not exist.')
        if row['deleted_at'] is not None:
            raise ValueError('This referral is in Trash. Restore it before making changes.')
        return row

    def _require_revision(self, db, case_id, expected_revision):
        case = self._require_active(db, case_id)
        if case['status'] == 'processing' or case['revision'] != expected_revision:
            raise ValueError('This referral changed in another window. Your edits are retained; compare with the latest referral before saving.')

    def working_drafts(self, case_id):
        with self.connect() as db:
            return [dict(row) for row in db.execute('SELECT * FROM working_drafts WHERE case_id=? ORDER BY updated DESC', (case_id,))]

    def recoverable_cases(self):
        with self.connect() as db:
            return {row[0] for row in db.execute('SELECT DISTINCT case_id FROM working_drafts')}

    def save_working_draft(self, case_id, draft_id, draft, replaces=None):
        with self.connect() as db:
            self._require_active(db, case_id)
            db.execute('INSERT INTO working_drafts VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET updated=excluded.updated,payload=excluded.payload WHERE working_drafts.case_id=excluded.case_id',
                       (draft_id, case_id, now(), json.dumps(draft)))
            if replaces and replaces != draft_id:
                db.execute('DELETE FROM working_drafts WHERE id=? AND case_id=?', (replaces, case_id))

    def delete_working_draft(self, case_id, draft_id):
        with self.connect() as db:
            db.execute('DELETE FROM working_drafts WHERE id=? AND case_id=?', (draft_id, case_id))

    def trash_case(self, case_id):
        with self.connect() as db:
            case = self._require_active(db, case_id)
            if case['status'] == 'processing' or db.execute("SELECT 1 FROM jobs WHERE case_id=? AND status='running'", (case_id,)).fetchone():
                raise ValueError('This referral is processing. Wait for it to finish before deleting.')
            stamp = now()
            db.execute('UPDATE cases SET deleted_at=?,updated=? WHERE id=?', (stamp, stamp, case_id))
            db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)', (case_id, stamp, 'referral_trashed', '{}'))

    def purge_case(self, case_id):
        """Erase a referral that is already in Trash, with its documents and history. Cannot be undone."""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT deleted_at FROM cases WHERE id=?', (case_id,)).fetchone()
            if row is None:
                return
            if row['deleted_at'] is None:
                raise ValueError('Move the referral to Trash before deleting it for good.')
            if db.execute("SELECT 1 FROM jobs WHERE case_id=? AND status='running'", (case_id,)).fetchone():
                raise ValueError('This referral is being read. Wait for it to finish before deleting.')
            files = [self.root / 'documents' / (r['id'] + '.bin') for r in db.execute('SELECT id FROM documents WHERE case_id=?', (case_id,))]
            for table in ('working_drafts', 'messages', 'events', 'jobs', 'documents'):
                db.execute(f'DELETE FROM {table} WHERE case_id=?', (case_id,))
            db.execute('DELETE FROM cases WHERE id=?', (case_id,))
            # Saved readings are only a speed-up and hold what the documents said, so they go too.
            db.execute('DELETE FROM extraction_cache')
        for path in files:
            path.unlink(missing_ok=True)

    def restore_case(self, case_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT deleted_at FROM cases WHERE id=?', (case_id,)).fetchone()
            if row is None:
                raise ValueError('Case does not exist.')
            if row['deleted_at'] is None:
                return
            stamp = now()
            db.execute('UPDATE cases SET deleted_at=NULL,updated=? WHERE id=?', (stamp, case_id))
            db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)', (case_id, stamp, 'referral_restored', '{}'))

    def get(self, case_id):
        with self.connect() as db:
            row = db.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
        if not row:
            raise ValueError('Case does not exist.')
        return dict(row)

    def documents(self, case_id):
        with self.connect() as db:
            return [Document.model_validate_json(x[0]) for x in db.execute('SELECT payload FROM documents WHERE case_id=? ORDER BY rowid', (case_id,))]

    def add_document(self, case_id, document, data):
        with self.connect() as db:
            self._require_active(db, case_id)
            exists = db.execute('SELECT id FROM documents WHERE case_id=? AND hash=?', (case_id, document.sha256)).fetchone()
            if exists:
                return False
            target = self.root / 'documents' / (document.document_id + '.bin')
            target.write_bytes(data)
            document.original_path = str(target.relative_to(self.root))
            db.execute('INSERT INTO documents VALUES(?,?,?,?)', (document.document_id, case_id, document.sha256, document.model_dump_json()))
            db.execute("UPDATE cases SET revision=revision+1,approved_revision=NULL,status='pending',result=NULL,updated=? WHERE id=?", (now(), case_id))
            db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)', (case_id, now(), 'document_added', json.dumps({'document_id': document.document_id})))
        return True

    def update_document(self, document):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT case_id FROM documents WHERE id=?', (document.document_id,)).fetchone()
            if row is None:
                raise ValueError('Document does not exist.')
            self._require_active(db, row['case_id'])
            db.execute('UPDATE documents SET payload=? WHERE id=?', (document.model_dump_json(), document.document_id))

    def set_document_excluded(self, case_id, document_id, excluded, reason):
        if not reason.strip():
            raise ValueError('Explain why this document is excluded or restored.')
        document = next((d for d in self.documents(case_id) if d.document_id == document_id), None)
        if document is None:
            raise ValueError('Document does not belong to this case.')
        document.status = 'excluded' if excluded else 'error'
        document.error = 'Excluded by staff: ' + reason if excluded else 'Restored by staff; reprocessing required.'
        with self.connect() as db:
            self._require_active(db, case_id)
            db.execute('UPDATE documents SET payload=? WHERE id=?', (document.model_dump_json(), document_id))
            db.execute("UPDATE cases SET revision=revision+1,approved_revision=NULL,result=NULL,status='pending',updated=? WHERE id=?", (now(), case_id))
            db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)', (case_id, now(), 'document_excluded' if excluded else 'document_restored', json.dumps({'document_id': document_id, 'reason': reason})))

    def start_job(self, case_id):
        job = uuid.uuid4().hex
        with self.connect() as db:
            self._require_active(db, case_id)
            db.execute("UPDATE jobs SET status='interrupted',finished=?,error='Superseded by an explicit retry.' WHERE case_id=? AND status='running'", (now(), case_id))
            db.execute("INSERT INTO jobs(id,case_id,status,started) VALUES(?,?,'running',?)", (job, case_id, now()))
            db.execute("UPDATE cases SET status='processing',approved_revision=NULL,revision=revision+1 WHERE id=?", (case_id,))
            db.execute('UPDATE jobs SET revision=(SELECT revision FROM cases WHERE id=?) WHERE id=?', (case_id, job))
        return job

    def finish_job(self, job, result=None, error=None, raw_result=None):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM jobs WHERE id=?', (job,)).fetchone()
            if row is None:
                return False
            case_id = row['case_id']
            case = db.execute('SELECT revision,deleted_at FROM cases WHERE id=?', (case_id,)).fetchone()
            if case is None or case['deleted_at'] is not None or row['status'] != 'running' or row['revision'] != case['revision']:
                db.execute("UPDATE jobs SET status='superseded',finished=? WHERE id=?", (now(), job))
                return False
            db.execute('UPDATE jobs SET status=?,finished=?,error=?,metadata=? WHERE id=?',
                       ('failed' if error else 'complete', now(), error, json.dumps(result.metadata if result else {}), job))
            if result:
                blob = result.model_dump_json()
                db.execute('UPDATE cases SET result=?,raw_result=?,status=?,title=?,updated=? WHERE id=?',
                           (blob, (raw_result or result).model_dump_json(), result.status, result.facts.values.get('patient_name') or 'Identity unresolved', now(), case_id))
            else:
                db.execute("UPDATE cases SET status='processing_failed',result=NULL,updated=? WHERE id=?", (now(), case_id))
            db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)', (case_id, now(), 'processing_finished', json.dumps({'job': job, 'error': error, 'result': result.model_dump() if result else None})))
            return True

    def cached_extraction(self, key):
        from .models import Extraction
        with self.connect() as db:
            row = db.execute('SELECT payload FROM extraction_cache WHERE cache_key=?', (key,)).fetchone()
        return Extraction.model_validate_json(row[0]) if row else None

    def cache_extraction(self, key, extraction):
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO extraction_cache VALUES(?,?)', (key, extraction.model_dump_json()))

    def save_draft(self, case_id, result, corrections, resolutions, reason, *, expected_revision, working_draft_id=None):
        if not reason.strip():
            raise ValueError('Explain corrections and applicability decisions.')
        with self.connect() as db:
            self._require_revision(db, case_id, expected_revision)
            db.execute('UPDATE cases SET result=?,corrections=?,resolutions=?,approved_revision=NULL,revision=revision+1,status=?,updated=? WHERE id=?', (result.model_dump_json(), json.dumps(corrections), json.dumps(resolutions), result.status, now(), case_id))
            db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)', (case_id, now(), 'draft_saved', json.dumps({'corrections': corrections, 'resolutions': resolutions, 'note': reason})))
            db.execute('DELETE FROM working_drafts WHERE id=? AND case_id=?', (working_draft_id, case_id))

    def recover_jobs(self):
        with self.connect() as db:
            rows = db.execute("SELECT id,case_id FROM jobs WHERE status='running'").fetchall()
            for row in rows:
                db.execute("UPDATE jobs SET status='interrupted',finished=?,error='App stopped during processing. Retry this case.' WHERE id=?", (now(), row['id']))
                db.execute("UPDATE cases SET status='interrupted',approved_revision=NULL,result=NULL WHERE id=? AND deleted_at IS NULL", (row['case_id'],))
        return len(rows)

    def save_review(self, case_id, result, corrections, resolutions, reason, draft, seconds=0, *, expected_revision, working_draft_id=None):
        if not reason.strip():
            raise ValueError('Enter a review note explaining corrections or confirming review.')
        with self.connect() as db:
            self._require_revision(db, case_id, expected_revision)
            result.draft = draft
            result.metadata['staff_reviewed'] = True
            db.execute('UPDATE cases SET result=?,corrections=?,resolutions=?,status=?,title=?,approved_revision=revision+1,revision=revision+1,updated=? WHERE id=?',
                       (result.model_dump_json(), json.dumps(corrections), json.dumps(resolutions), result.status, result.facts.values.get('patient_name') or 'Identity unresolved', now(), case_id))
            db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)',
                       (case_id, now(), 'staff_review', json.dumps({'corrections': corrections, 'resolutions': resolutions, 'note': reason, 'review_seconds': seconds, 'draft': draft})))
            db.execute('DELETE FROM working_drafts WHERE id=? AND case_id=?', (working_draft_id, case_id))

    def prior_referrals(self, exclude):
        with self.connect() as db:
            rows = db.execute("SELECT id,result FROM cases WHERE id<>? AND deleted_at IS NULL AND result IS NOT NULL AND result<>'' ORDER BY updated DESC", (exclude,))
            return [{'case_id': row['id'], 'status': 'active',
                     'fields': CaseReview.model_validate_json(row['result']).facts.values} for row in rows]

    def message(self, case_id, role, content):
        with self.connect() as db:
            self._require_active(db, case_id)
            db.execute('INSERT INTO messages(case_id,role,content,at) VALUES(?,?,?,?)', (case_id, role, content, now()))

    def messages(self, case_id):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT role,content FROM messages WHERE case_id=? ORDER BY id', (case_id,))]

    def record_next_step(self, case_id, decision, items, recipient=None, request=None):
        """Log the reviewer's choice: keep processing, or ask the referrer for the listed items."""
        if decision not in ('continue', 'request'):
            raise ValueError('Choose continue or request.')
        if decision == 'request' and not items:
            raise ValueError('Choose at least one item to request from the referrer.')
        status = 'awaiting_referrer' if decision == 'request' else 'continued_with_open_items' if items else None
        with self.connect() as db:
            if self._require_active(db, case_id)['status'] == 'processing':
                raise ValueError('Wait for processing to finish before recording a next step.')
            if status:
                db.execute('UPDATE cases SET status=?,updated=? WHERE id=?', (status, now(), case_id))
            db.execute('INSERT INTO events(case_id,at,kind,payload) VALUES(?,?,?,?)', (case_id, now(), 'next_step',
                       json.dumps({'decision': decision, 'items': items, 'recipient': recipient, 'request': request})))

    def latest_next_step(self, case_id):
        with self.connect() as db:
            row = db.execute("SELECT at,payload FROM events WHERE case_id=? AND kind='next_step' ORDER BY id DESC LIMIT 1", (case_id,)).fetchone()
        return dict(json.loads(row['payload']), at=row['at']) if row else None

    def events(self, case_id):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT at,kind,payload FROM events WHERE case_id=? ORDER BY id', (case_id,))]
