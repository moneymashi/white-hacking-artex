"""Validate the training catalogue and render a transaction for the local ARTEX DB."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def validate(doc):
    if doc.get('sample_only') is not True or doc.get('execution_enabled') is not False:
        raise ValueError('sample_only_required')
    assets, findings = doc['assets'], doc['findings']
    if len(assets) != 20 or len(findings) != 20:
        raise ValueError('expected_twenty_each')
    keys = {a['sample_id'] for a in assets}
    if len(keys) != 20 or len({f['sample_id'] for f in findings}) != 20:
        raise ValueError('duplicate_sample_id')
    for asset in assets:
        extra = asset['extra']
        if extra.get('sample') is not True or extra.get('scope_approved') is not False:
            raise ValueError('sample_metadata_required')
        if extra['sample_batch'] != doc['sample_batch']:
            raise ValueError('sample_batch_mismatch')
        host = urlsplit(asset.get('url', '')).hostname or asset.get('domain')
        if host and host != 'example.test' and not host.endswith('.example.test'):
            raise ValueError('reserved_domain_required')
        if asset.get('ip') and asset['ip'] not in {'192.0.2.10', '192.0.2.20'}:
            raise ValueError('documentation_ip_required')
    for finding in findings:
        if finding['status'] != 'pending' or not finding['name'].startswith('[샘플·미검증]'):
            raise ValueError('unverified_pending_required')
        if not finding['asset_refs'] or not set(finding['asset_refs']) <= keys:
            raise ValueError('unknown_asset_reference')
        if finding['severity'] not in {'critical', 'high', 'medium', 'low'}:
            raise ValueError('invalid_severity')


def render_sql(doc):
    validate(doc)
    payload = json.dumps(doc, ensure_ascii=False)
    delimiter = '$artex_sample_catalog$'
    if delimiter in payload:
        raise ValueError('sql_delimiter_collision')
    return r'''\set ON_ERROR_STOP on
BEGIN;
SELECT pg_advisory_xact_lock(hashtext('artex-training-catalog'));
CREATE TEMP TABLE sample_catalog(doc jsonb) ON COMMIT DROP;
INSERT INTO sample_catalog VALUES (''' + delimiter + payload + delimiter + r'''::jsonb);
INSERT INTO companies(name,nkey)
SELECT doc->'company'->>'name',doc->'company'->>'nkey' FROM sample_catalog
ON CONFLICT(nkey) DO NOTHING;
INSERT INTO assets(type,company_id,company_source,domain,root_domain,ip,c_segment,
 record_type,record_value,bound_domains,bundle_id,app_name,category,app_description,
 url,port,service_type,service_name,page_title,auth,method,params,extra)
SELECT a->>'type',c.id,'explicit',a->>'domain',a->>'root_domain',a->>'ip',
 (a->>'c_segment')::cidr,a->>'record_type',
 ARRAY(SELECT jsonb_array_elements_text(COALESCE(a->'record_value','[]'))),
 ARRAY(SELECT jsonb_array_elements_text(COALESCE(a->'bound_domains','[]'))),
 a->>'bundle_id',a->>'app_name',a->>'category',a->>'app_description',a->>'url',
 (a->>'port')::integer,a->>'service_type',a->>'service_name',a->>'page_title',
 ARRAY(SELECT jsonb_array_elements(COALESCE(a->'auth','[]'))),a->>'method',
 ARRAY(SELECT jsonb_array_elements(COALESCE(a->'params','[]'))),a->'extra'
FROM sample_catalog d CROSS JOIN LATERAL jsonb_array_elements(d.doc->'assets') a
JOIN companies c ON c.nkey=d.doc->'company'->>'nkey'
WHERE NOT EXISTS(SELECT 1 FROM assets existing
 WHERE existing.extra->>'sample_batch'=d.doc->>'sample_batch'
 AND existing.extra->>'sample_id'=a->>'sample_id');
INSERT INTO findings(name,vulnclass,severity,summary,evidence,worker,asset_ids,status,report)
SELECT f->>'name',f->>'vulnclass',f->>'severity',f->>'summary',f->>'evidence',
 d.doc->>'sample_batch',
 (SELECT jsonb_agg(a.id ORDER BY a.id) FROM assets a
  WHERE a.extra->>'sample_batch'=d.doc->>'sample_batch'
  AND a.extra->>'sample_id' IN (SELECT jsonb_array_elements_text(f->'asset_refs'))),
 'pending',f->>'report'
FROM sample_catalog d CROSS JOIN LATERAL jsonb_array_elements(d.doc->'findings') f
WHERE NOT EXISTS(SELECT 1 FROM findings existing
 WHERE existing.worker=d.doc->>'sample_batch' AND existing.name=f->>'name');
DO $check$
DECLARE batch text; n_assets integer; n_findings integer;
BEGIN
 SELECT doc->>'sample_batch' INTO batch FROM sample_catalog;
 SELECT count(*) INTO n_assets FROM assets WHERE extra->>'sample_batch'=batch;
 SELECT count(*) INTO n_findings FROM findings WHERE worker=batch;
 IF n_assets<>20 OR n_findings<>20 THEN
  RAISE EXCEPTION 'sample count mismatch: assets %, findings %',n_assets,n_findings;
 END IF;
END $check$;
COMMIT;
SELECT 'assets' AS kind,count(*) FROM assets
 WHERE extra->>'sample_batch'='artex-training-20261205'
UNION ALL SELECT 'findings',count(*) FROM findings WHERE worker='artex-training-20261205';
'''


def main():
    raise SystemExit('운영 샘플 입력은 2026-12-06부터 비활성화되었습니다. 이 파일은 이전 입력의 감사 기록입니다.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sql', type=Path, required=True)
    args = parser.parse_args()
    doc = json.loads((ROOT/'config/artex-sample-catalog.json').read_text())
    args.sql.parent.mkdir(parents=True, exist_ok=True)
    args.sql.write_text(render_sql(doc))
    print('검증된 샘플: 자산 20, 미검증 취약점 시나리오 20. SQL:', args.sql)


if __name__ == '__main__':
    main()
