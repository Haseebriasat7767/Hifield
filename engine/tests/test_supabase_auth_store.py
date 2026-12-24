import unittest
from types import SimpleNamespace

from app import supabase_auth_store as store


class FakeQuery:
    def __init__(self, client, table):
        self.client, self.table = client, table
        self.filters, self.limit_value = [], None
        self.operation, self.payload = "select", None
        self.ordering = []
        self.fields = "*"
        self.negated = False

    @property
    def not_(self):
        self.negated = True
        return self

    def select(self, fields="*"):
        self.fields = fields
        return self

    def insert(self, payload):
        self.operation, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.operation, self.payload = "update", payload
        return self

    def eq(self, key, value):
        self.filters.append((key, "eq", value))
        return self

    def is_(self, key, value):
        self.filters.append((key, "not_is" if self.negated else "is", value))
        self.negated = False
        return self

    def gte(self, key, value):
        self.filters.append((key, "gte", value))
        return self

    def lt(self, key, value):
        self.filters.append((key, "lt", value))
        return self

    def order(self, key, desc=False):
        self.ordering.append((key, desc))
        return self

    def limit(self, value):
        self.limit_value = value
        return self

    def _matches(self, row):
        for key, op, value in self.filters:
            current = row.get(key)
            if op == "eq" and current != value:
                return False
            if op == "is" and ((value == "null" and current is not None) or (value != "null" and current is not value)):
                return False
            if op == "not_is" and ((value == "null" and current is None) or (value != "null" and current is value)):
                return False
            if op == "gte" and (current is None or current < value):
                return False
            if op == "lt" and (current is None or current >= value):
                return False
        return True

    def execute(self):
        rows = self.client.tables.setdefault(self.table, [])
        if self.operation == "insert":
            rows.append(dict(self.payload))
            result = [dict(self.payload)]
        else:
            matched = [row for row in rows if self._matches(row)]
            if self.operation == "update":
                for row in matched:
                    row.update(self.payload)
            result = [dict(row) for row in matched]
        for key, desc in reversed(self.ordering):
            result.sort(key=lambda row: row.get(key) or 0, reverse=desc)
        if self.limit_value is not None:
            result = result[:self.limit_value]
        if self.fields != "*":
            selected = {field.strip() for field in self.fields.split(",")}
            result = [{key: value for key, value in row.items() if key in selected} for row in result]
        return SimpleNamespace(data=result)


class FakeClient:
    def __init__(self):
        self.tables = {}
        self.rpc_calls = []

    def table(self, name):
        return FakeQuery(self, name)

    def rpc(self, name, params):
        self.rpc_calls.append((name, params))
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=[{
            "status": "rotated", "user_id": "user-a", "family_id": "family-a"
        }]))


class SupabaseAuthStoreTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()

    def test_user_records_are_durable_and_password_hash_is_not_returned_in_profile(self):
        created = store.create_user("user-a", "a@example.test", "scrypt-hash", 10, client=self.client)
        self.assertEqual(created["id"], "user-a")
        self.assertNotIn("password_hash", created)
        found = store.get_user_by_email("a@example.test", client=self.client)
        self.assertEqual(found["password_hash"], "scrypt-hash")

    def test_current_user_requires_live_owner_bound_session(self):
        store.create_user("user-a", "a@example.test", "hash", 10, client=self.client)
        store.create_session("session-a", "user-a", "family-a", 10, 100, client=self.client)
        current = store.current_user("user-a", "session-a", 50, client=self.client)
        self.assertEqual(current["id"], "user-a")
        self.assertEqual(current["_refresh_family_id"], "family-a")
        self.assertIsNone(store.current_user("user-b", "session-a", 50, client=self.client))
        store.create_refresh_token("refresh-a", "user-a", "family-a", "token-hash", 10, 100, client=self.client)
        self.client.tables["hifield_auth_refresh_tokens"][0]["revoked_at"] = 40
        self.assertIsNone(store.current_user("user-a", "session-a", 50, client=self.client))
        self.client.tables["hifield_auth_refresh_tokens"][0]["revoked_at"] = None
        self.client.tables["hifield_auth_sessions"][0]["revoked_at"] = 40
        self.assertIsNone(store.current_user("user-a", "session-a", 50, client=self.client))

    def test_refresh_rotation_uses_single_atomic_postgres_rpc(self):
        result = store.rotate_refresh_token("old-hash", "new-hash", "new-id", 123, client=self.client)
        self.assertEqual(result["status"], "rotated")
        self.assertEqual(self.client.rpc_calls[0][0], "hifield_rotate_auth_refresh_token")
        self.assertEqual(self.client.rpc_calls[0][1]["p_token_hash"], "old-hash")

    def test_session_revocation_and_audit_are_owner_scoped(self):
        store.create_user("user-a", "a@example.test", "hash", 10, client=self.client)
        store.create_session("session-a", "user-a", "family-a", 10, 100, client=self.client)
        self.assertTrue(store.revoke_session("user-a", "session-a", 50, client=self.client))
        self.assertEqual(self.client.tables["hifield_auth_sessions"][0]["revoked_at"], 50)
        self.assertEqual(self.client.tables["hifield_security_audit_events"][0]["action"], "session.family_revoked")
        self.assertFalse(store.revoke_session("user-b", "session-a", 60, client=self.client))

    def test_audit_events_are_filtered_to_actor_and_page_size(self):
        store.audit("user-a", "a.event", "test", "1", 10, client=self.client)
        store.audit("user-b", "b.event", "test", "2", 11, client=self.client)
        result = store.list_audit_events("user-a", 10, client=self.client)
        self.assertEqual(len(result["events"]), 1)
        self.assertEqual(result["events"][0]["action"], "a.event")


if __name__ == "__main__":
    unittest.main()
