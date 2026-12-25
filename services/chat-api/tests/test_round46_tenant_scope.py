import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.tenant import add_tenant_scope
from app.memory.offboarding import restore_user_memories
from app.memory.viewer import load_visible_project_keys
from app.services.session_persistence_service import SessionPersistenceService


class Round46TenantScopeTests(unittest.TestCase):
    def test_rekey_execution_logs_stays_within_tenant(self):
        db = MagicMock()
        db.execution_logs.update_many = AsyncMock()
        db.execution_runs_v3.update_many = AsyncMock()
        with patch('app.services.session_persistence_service.get_db', return_value=db):
            asyncio.run(SessionPersistenceService()._rekey_execution_logs(
                session_id='sess-1', tenant_id='tenant-a',
                messages=[{'message_id': 'victim-msg'}],
            ))
        for collection in (db.execution_logs, db.execution_runs_v3):
            flt, update = collection.update_many.call_args.args
            scope = add_tenant_scope(
                {'message_id': {'$in': ['victim-msg']}, 'session_id': {'$ne': 'sess-1'}},
                'tenant-a',
            )
            self.assertEqual(flt, scope)
            self.assertEqual(update, {'$set': {'session_id': 'sess-1'}})
            self.assertNotIn('tenant_id', update['$set'])

    def test_visible_project_keys_keep_tenant_scope(self):
        cursor = MagicMock()
        cursor.to_list = AsyncMock(return_value=[])
        db = {'projects': MagicMock(find=MagicMock(return_value=cursor))}
        asyncio.run(load_visible_project_keys(db, 'tenant-a', 'user-1'))
        query = db['projects'].find.call_args.args[0]
        self.assertEqual(query, add_tenant_scope(
            {'status': {'$ne': 'archived'}, '$or': [{'user_id': 'user-1'}, {'member_user_ids': 'user-1'}]},
            'tenant-a',
        ))

    def test_restore_user_memories_includes_department_owned(self):
        db = {'memories': MagicMock(update_many=AsyncMock(return_value=MagicMock(modified_count=1)))}
        count = asyncio.run(restore_user_memories('tenant-a', 'user-1', db=db))
        self.assertEqual(count, 1)
        flt = db['memories'].update_many.call_args.args[0]
        self.assertIn({'scope': 'department', 'project_owner_id': 'user-1'}, flt['$or'])


if __name__ == '__main__':
    unittest.main()
