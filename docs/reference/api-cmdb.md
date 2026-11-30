# CMDB API reference — CIs and relations

Canonical reference for the CI (Configuration Item) and relation API served by
`backend/routers/nodes.py`, `backend/routers/links.py`, and `backend/routers/cis.py`.
Every path below is mounted under the `/api` prefix (`backend/main.py`).

Field shapes come from the Pydantic models in `backend/models/core.py` (`Node`, `Link`).
The entity model is described in [`modelo_entidad_relacion.md`](modelo_entidad_relacion.md).

## Worked example: login → create CI → create relation → read graph

```bash
API=http://localhost:8000/api

# 1. Login (OAuth2 password form). Returns {"access_token": "...", "token_type": "bearer"}.
TOKEN=$(curl -s -X POST "$API/auth/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=admin&password=<password>" | jq -r .access_token)
AUTH="Authorization: Bearer $TOKEN"

# 2. Create (or update) two CIs. Only id, label, and type are required.
#    Geo coordinates go in location = {lat, long}.
curl -s -X POST "$API/nodes" -H "$AUTH" -H "Content-Type: application/json" -d '{
  "id": "ci-core-rtr-01",
  "label": "Core Router 01",
  "type": "router",
  "ip": "10.0.0.1",
  "location": {"lat": 40.4168, "long": -3.7038},
  "location_name": "Madrid HQ",
  "owner": "NetOps"
}'

curl -s -X POST "$API/nodes" -H "$AUTH" -H "Content-Type: application/json" -d '{
  "id": "ci-erp-app-01",
  "label": "ERP Application",
  "type": "application",
  "location": {"lat": 40.4168, "long": -3.7038}
}'

# 3. Create a relation. relationship must be in the whitelist (see below).
curl -s -X POST "$API/links" -H "$AUTH" -H "Content-Type: application/json" -d '{
  "source": "ci-erp-app-01",
  "target": "ci-core-rtr-01",
  "relationship": "DEPENDS_ON"
}'
# → {"message": "Link created"}

# 4. Read the topology. Optional filters: layer, location, owner.
curl -s "$API/graph/full" -H "$AUTH" | jq '{nodes: (.nodes | length), links: (.links | length)}'
```

Authentication accepts `Authorization: Bearer <token>` or the `access_token`
HttpOnly cookie set by the web UI. All endpoints below require an authenticated,
active user. Read endpoints apply data scoping: non-admin users only see CIs in their
allowed locations.

## Endpoints

### CIs — `backend/routers/nodes.py` (prefix `/api/nodes`)

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/nodes` | authenticated | List all CIs visible to the user |
| `POST` | `/api/nodes` | `CI_EDIT` | Create or update a CI (upsert by `id`); body is a `Node` |
| `DELETE` | `/api/nodes/{node_id}` | `CI_DELETE` | Delete a CI |
| `GET` | `/api/nodes/{node_id}/usage` | none checked | Count relationships incident to the CI |
| `PUT` | `/api/nodes/{node_id}/metadata` | `CI_EDIT` | Update `status`, `pollingInterval`, `owner`, `location_name`, `metadata`; AI roles cannot touch identity or inventory fields |
| `POST` | `/api/nodes/upload` | `CI_EDIT` | Bulk import CIs from an `.xlsx` file (multipart field `file`, max 5 MB) |
| `GET` | `/api/nodes/template` | `CI_EDIT` | Download the `.xlsx` import template |
| `GET` | `/api/nodes/search?q=` | authenticated | Search CIs by text; `q` needs at least 2 characters |
| `GET` | `/api/nodes/{node_id}/metrics` | none checked | List metrics applicable to the CI |

### Relations and topology — `backend/routers/links.py` (no extra prefix)

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/links` | authenticated | List relations visible to the user |
| `POST` | `/api/links` | `CI_EDIT` | Create one relation; body is a `Link` |
| `DELETE` | `/api/links` | `CI_DELETE` | Delete one relation; body is a `Link` |
| `POST` | `/api/cis/relationships` | authenticated | Relations for a set of CIs; body `{"ci_ids": [...]}` |
| `POST` | `/api/links/mass/simulate` | `CI_EDIT` | Preview a bulk create; body `{source_filter, target_filter, relationship}` |
| `POST` | `/api/links/mass` | `CI_EDIT` | Execute a bulk create; same body as simulate |
| `DELETE` | `/api/links/mass` | `CI_DELETE` | Bulk delete; body `{source_filter, target_filter, relationship}` |
| `PUT` | `/api/links/mass` | `CI_EDIT` | Bulk retype; body `{source_filter, target_filter, old_relationship, new_relationship}` |
| `GET` | `/api/graph/full` | authenticated | Full topology `{nodes, links}`; optional query `layer`, `location`, `owner` |

### Applied dictionaries — `backend/routers/cis.py` (prefix `/api/cis`)

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/cis/{ci_id}/applied-dictionary` | authenticated | Read the dictionary applied to the CI, or `null` |
| `PUT` | `/api/cis/{ci_id}/dictionary-exclusions` | authenticated | Update the CI's dictionary exclusions |
| `DELETE` | `/api/cis/{ci_id}/applied-dictionary` | authenticated | Remove the applied dictionary |

Verify this list against the code with:

```bash
grep -rn "@router\." backend/routers/nodes.py backend/routers/links.py backend/routers/cis.py
```

## `Node` (CI) payload

Only `id`, `label`, and `type` are required. The human-facing "name" of a CI is the
API key `label`; there is no `name` field.

| Key | Type | Required | Default | Notes |
| --- | --- | --- | --- | --- |
| `id` | `str` | yes | — | Canonical CI identifier; `POST` upserts by this key |
| `label` | `str` | yes | — | Display name |
| `type` | `str` | yes | — | Category (router, server, switch, application, ...) |
| `status` | `str` | no | `"OK"` | General status |
| `ip` | `str` | no | `null` | Hostname or IP |
| `public_ip` | `str` | no | `null` | Must be a valid IPv4/IPv6 address; invalid values return `422` |
| `location` | `{lat, long}` | no | `null` | Stored as a Neo4j `point`; both keys are needed to set it |
| `location_name` | `str` | no | `null` | Readable site name |
| `owner` | `str` | no | `null` | Responsible group |
| `pollingInterval` | `int` | no | `60` | Seconds |
| `snmp` | `dict` or JSON `str` | no | `null` | SNMP credentials/config |
| `brand`, `model`, `serialNumber`, `firmwareVersion` | `str` | no | `null` | Inventory |
| `metadata` | `dict` | no | `{}` | Free-form metadata |
| `metrics` | `list[dict]` | no | `[]` | Metric bindings |

## `Link` (relation) payload

| Key | Type | Required | Notes |
| --- | --- | --- | --- |
| `source` | `str` | yes | Source CI `id` |
| `target` | `str` | yes | Target CI `id` |
| `relationship` | `str` | yes | One of the whitelist below |
| `id` | `str` | no | Relation id |
| `source_label`, `target_label` | `str` | no | Display helpers |
| `medium` | `vpn` \| `sd_wan` \| `satellite` | no | Tunnel medium; any other value returns `400 invalid medium` |

### Relationship whitelist

`POST /api/links` and the mass endpoints accept only the types in
`SUPPORTED_CI_RELATIONSHIP_TYPES` (`backend/services/relationship_types.py`):

`CONNECTS_TO`, `DEPENDS_ON`, `HOSTED_ON`, `MANAGES`, `USES`, `PROVIDES`

`HAS_METRIC` (system) and `RUNS_ON` (read-only) appear in graph reads but cannot be
created through this API. Business-service edges such as `BELONGS_TO` are not in the
whitelist; seed them with Cypher (see `docs/domain/business-model.md`).

## Errors

| Status | When |
| --- | --- |
| `207` | `POST /api/nodes/upload` processed the file but some rows failed validation (unknown `Owner` or `NetworkLayer`); body `{"message", "errors"}` lists up to 10 rows |
| `400` | Invalid `medium`, `relationship` outside the whitelist, non-`.xlsx` upload, or `q` shorter than 2 characters |
| `401` | Missing or invalid token |
| `403` | Missing permission, e.g. `Permission denied: CI_EDIT required` |
| `413` | Upload larger than 5 MB |
| `422` | Payload fails `Node`/`Link` validation |

An unsupported `relationship` (on `POST`/`DELETE /api/links` and the mass endpoints)
returns `400` with `{"detail": "Invalid relationship type: <value>", "allowed": [...]}`
and writes nothing.

Tunnel relations (`medium` set) must also satisfy the hub rule enforced by
`validate_tunnel_endpoint_hub` in `backend/services/link_service.py`; a violation is
rejected before anything is written.
