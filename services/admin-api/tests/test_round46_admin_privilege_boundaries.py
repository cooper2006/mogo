import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from fastapi import HTTPException

from app.api.operations_access import get_system_operator
from app.common.approval_kernel import ApprovalActorMismatchError, ApprovalKernel, ApprovalSource
from app.repositories.org_user_repository import assert_tenant_role_name


class Round46AdminPrivilegeBoundaryTests(unittest.TestCase):
    def test_system_operator_allows_tenant_system_admin(self):
        operator = {'tenant_id': 'tenant-a', 'group_code': 'system_admin'}
        self.assertEqual(asyncio.run(get_system_operator(operator)), operator)
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(get_system_operator({'tenant_id': 'tenant-a', 'group_code': 'platform_admin'}))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_reserved_platform_role_names_rejected_for_tenant_accounts(self):
        for role in ('平台管理员', '平台超级管理员', 'platform_admin', 'full_access_admin'):
            with self.assertRaises(ValueError):
                assert_tenant_role_name(role)
        assert_tenant_role_name('租户管理员')

    def test_unassigned_approval_rejects_empty_actor(self):
        db = MagicMock()
        db.__getitem__.return_value.find_one = AsyncMock(return_value={
            'ticket_id': 't1', 'approver_id': '', 'actor_id': 'requester',
            'state': 'pending', 'revision': 0,
        })
        kernel = ApprovalKernel(db=db, audit_db=db)
        with self.assertRaises(ApprovalActorMismatchError):
            asyncio.run(kernel.decide(
                source=ApprovalSource.TOOL, source_id='a1', tenant_id='tenant-a',
                actor_id='', approved=True,
            ))


if __name__ == '__main__':
    unittest.main()
