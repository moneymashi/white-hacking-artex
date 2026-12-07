// evidence-ingest registers only assets supported by a sealed real observation run.
package main

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"fmt"
	_ "github.com/jackc/pgx/v5/stdlib"
	"golang.org/x/net/publicsuffix"
	"os"
	"path/filepath"
	"strings"
	"time"
)

var allowed = map[string]bool{"www.kblife.co.kr": true, "m.kblife.co.kr": true, "omobile.kblife.co.kr": true, "id.kblife.co.kr": true, "sfa.kblife.co.kr": true, "www.kbgoldenlife.co.kr": true, "m.kbgoldenlife.co.kr": true, "sfa-ftr.kblife.co.kr": true}

type site struct {
	Host    string `json:"host"`
	Network struct {
		Status    string   `json:"status"`
		Addresses []string `json:"addresses"`
		Public    bool     `json:"dns_public"`
		HTTP      *int     `json:"http_status"`
		Observed  string   `json:"observed_at"`
	} `json:"network"`
	Browser struct {
		HTTP *int `json:"http_status"`
	} `json:"browser"`
}
type manifest struct {
	Run       string `json:"run_id"`
	Date      string `json:"date"`
	Sites     []site `json:"sites"`
	Artifacts []struct {
		Path  string `json:"path"`
		Bytes int64  `json:"bytes"`
		Hash  string `json:"sha256"`
	} `json:"artifacts"`
}

func hash(data []byte) string { sum := sha256.Sum256(data); return hex.EncodeToString(sum[:]) }
func run() error {
	if len(os.Args) != 2 {
		return fmt.Errorf("manifest_path_required")
	}
	file := os.Args[1]
	data, err := os.ReadFile(file)
	if err != nil {
		return err
	}
	folder := filepath.Dir(file)
	var m manifest
	if err = json.Unmarshal(data, &m); err != nil {
		return err
	}
	var seal struct {
		Hash string `json:"manifest_sha256"`
	}
	s, err := os.ReadFile(filepath.Join(folder, "COMPLETE.json"))
	if err != nil {
		return err
	}
	if json.Unmarshal(s, &seal) != nil || seal.Hash != hash(data) {
		return fmt.Errorf("manifest_seal_invalid")
	}
	for _, a := range m.Artifacts {
		clean := filepath.Clean(a.Path)
		if filepath.IsAbs(clean) || strings.HasPrefix(clean, "..") {
			return fmt.Errorf("artifact_path_rejected")
		}
		p := filepath.Join(folder, clean)
		resolved, e := filepath.EvalSymlinks(p)
		if e != nil {
			return e
		}
		abs, _ := filepath.Abs(folder)
		if !strings.HasPrefix(resolved, abs+string(os.PathSeparator)) {
			return fmt.Errorf("artifact_path_escape")
		}
		blob, e := os.ReadFile(p)
		if e != nil {
			return e
		}
		if int64(len(blob)) != a.Bytes || hash(blob) != a.Hash {
			return fmt.Errorf("artifact_integrity_failed")
		}
	}
	if len(m.Sites) != 8 {
		return fmt.Errorf("expected_eight_hosts")
	}
	seen := map[string]bool{}
	for _, s := range m.Sites {
		if !allowed[s.Host] || seen[s.Host] {
			return fmt.Errorf("host_scope_invalid")
		}
		seen[s.Host] = true
	}
	conn, err := sql.Open("pgx", os.Getenv("ARTEX_PG_DSN"))
	if err != nil {
		return fmt.Errorf("db_open_failed")
	}
	defer conn.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	tx, err := conn.BeginTx(ctx, nil)
	if err != nil {
		return fmt.Errorf("db_connect_failed")
	}
	defer tx.Rollback()
	count := 0
	for _, s := range m.Sites {
		if !s.Network.Public {
			continue
		}
		root, e := publicsuffix.EffectiveTLDPlusOne(s.Host)
		if e != nil {
			return e
		}
		var company int64
		err = tx.QueryRowContext(ctx, `INSERT INTO companies(name,nkey) VALUES($1,$2) ON CONFLICT(nkey) DO UPDATE SET name=EXCLUDED.name RETURNING id`, "공개 관찰 자산 · "+root, "observed:"+root).Scan(&company)
		if err != nil {
			return err
		}
		extra, _ := json.Marshal(map[string]any{"sample": false, "evidence_run_id": m.Run, "evidence_date": m.Date, "manifest_sha256": seal.Hash, "observed_at": s.Network.Observed, "assessment_kind": "public_read_only_baseline", "ownership_verified": false, "attribution_basis": "observed_domain_dns_relation; company groups are not proof of IP ownership"})
		_, err = tx.ExecContext(ctx, `INSERT INTO assets(type,company_id,company_source,domain,root_domain,extra) VALUES('root_domain',$1,'explicit',$2,$2,$3) ON CONFLICT(domain) WHERE type='root_domain' DO UPDATE SET extra=assets.extra||EXCLUDED.extra,last_seen=now()`, company, root, string(extra))
		if err != nil {
			return err
		}
		ips, _ := json.Marshal(s.Network.Addresses)
		_, err = tx.ExecContext(ctx, `INSERT INTO assets(type,company_id,company_source,domain,root_domain,record_type,record_value,extra) VALUES('subdomain',$1,'explicit',$2,$3,'DNS',ARRAY(SELECT jsonb_array_elements_text($4::jsonb)),$5) ON CONFLICT(domain,COALESCE(record_type,'')) WHERE type='subdomain' DO UPDATE SET record_value=EXCLUDED.record_value,extra=assets.extra||EXCLUDED.extra,last_seen=now()`, company, s.Host, root, string(ips), string(extra))
		if err != nil {
			return err
		}
		for _, ip := range s.Network.Addresses {
			_, err = tx.ExecContext(ctx, `INSERT INTO assets(type,company_id,company_source,ip,bound_domains,extra) VALUES('ip',$1,'explicit',$2,ARRAY[$3],$4) ON CONFLICT(ip) WHERE type='ip' DO UPDATE SET bound_domains=ARRAY(SELECT DISTINCT unnest(assets.bound_domains||EXCLUDED.bound_domains)),extra=assets.extra||EXCLUDED.extra,last_seen=now()`, company, ip, s.Host, string(extra))
			if err != nil {
				return err
			}
		}
		if s.Network.HTTP != nil {
			url := "https://" + s.Host + "/"
			_, err = tx.ExecContext(ctx, `INSERT INTO assets(type,company_id,company_source,url,domain,root_domain,port,service_type,service_name,status_code,extra) VALUES('service',$1,'explicit',$2,$3,$4,443,'http','https',$5,$6) ON CONFLICT(url) WHERE type='service' AND service_type='http' DO UPDATE SET status_code=EXCLUDED.status_code,extra=assets.extra||EXCLUDED.extra,last_seen=now()`, company, url, s.Host, root, *s.Network.HTTP, string(extra))
			if err != nil {
				return err
			}
			if s.Browser.HTTP != nil {
				_, err = tx.ExecContext(ctx, `INSERT INTO assets(type,company_id,company_source,url,domain,root_domain,port,method,extra) VALUES('endpoint',$1,'explicit',$2,$3,$4,443,'GET',$5) ON CONFLICT(url,method) WHERE type='endpoint' DO UPDATE SET extra=assets.extra||EXCLUDED.extra,last_seen=now()`, company, url, s.Host, root, string(extra))
				if err != nil {
					return err
				}
			}
			count++
		}
	}
	if err = tx.Commit(); err != nil {
		return err
	}
	fmt.Printf("{\"run_id\":%q,\"http_services_observed\":%d}\n", m.Run, count)
	return nil
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "evidence_ingest_failed:", err)
		os.Exit(1)
	}
}
