-- Additive, tenant-scoped PE/VC persistence schema.
-- Apply only after review on a disposable Preview branch.
BEGIN;

CREATE TABLE IF NOT EXISTS public.pevc_source_documents (
  owner_id text NOT NULL CHECK (owner_id ~ '^[0-9a-f]{64}$'),
  record_id text NOT NULL,
  entity_id text NOT NULL,
  status text NOT NULL DEFAULT 'REVIEW_REQUIRED' CHECK (status IN ('DRAFT','REVIEW_REQUIRED','REJECTED')),
  payload jsonb NOT NULL,
  payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
  source_fingerprint text NOT NULL CHECK (source_fingerprint ~ '^[0-9a-f]{64}$'),
  created_by text NOT NULL CHECK (created_by ~ '^[0-9a-f]{64}$'),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (owner_id, record_id)
);
CREATE TABLE IF NOT EXISTS public.pevc_diligence_checks (LIKE public.pevc_source_documents INCLUDING ALL);
CREATE TABLE IF NOT EXISTS public.pevc_model_assumptions (LIKE public.pevc_source_documents INCLUDING ALL);
CREATE TABLE IF NOT EXISTS public.pevc_model_runs (LIKE public.pevc_source_documents INCLUDING ALL);
CREATE TABLE IF NOT EXISTS public.pevc_valuation_outputs (LIKE public.pevc_source_documents INCLUDING ALL);
CREATE TABLE IF NOT EXISTS public.pevc_investment_memo_versions (LIKE public.pevc_source_documents INCLUDING ALL);

CREATE TABLE IF NOT EXISTS public.pevc_audit_events (
  event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id text NOT NULL CHECK (owner_id ~ '^[0-9a-f]{64}$'),
  actor_id text NOT NULL CHECK (actor_id ~ '^[0-9a-f]{64}$'),
  entity_id text NOT NULL,
  record_kind text NOT NULL CHECK (record_kind IN
    ('source_document','diligence_check','model_assumption','model_run','valuation_output','investment_memo')),
  record_id text NOT NULL,
  operation text NOT NULL CHECK (operation IN ('CREATE')),
  payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
  outcome text NOT NULL CHECK (outcome IN ('SUCCESS')),
  created_at timestamptz NOT NULL DEFAULT now()
);

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'pevc_source_documents','pevc_diligence_checks','pevc_model_assumptions',
    'pevc_model_runs','pevc_valuation_outputs','pevc_investment_memo_versions',
    'pevc_audit_events'
  ] LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', t || '_owner_policy', t);
    EXECUTE format(
      'CREATE POLICY %I ON public.%I FOR ALL TO ai_equity_preview_runtime USING (owner_id = NULLIF(current_setting(''app.current_owner_id'', true), '''')) WITH CHECK (owner_id = NULLIF(current_setting(''app.current_owner_id'', true), ''''))',
      t || '_owner_policy', t
    );
  END LOOP;
END $$;

GRANT SELECT, INSERT ON public.pevc_source_documents,
  public.pevc_diligence_checks, public.pevc_model_assumptions,
  public.pevc_model_runs, public.pevc_valuation_outputs,
  public.pevc_investment_memo_versions TO ai_equity_preview_runtime;
GRANT SELECT, INSERT ON public.pevc_audit_events TO ai_equity_preview_runtime;
GRANT USAGE, SELECT ON SEQUENCE public.pevc_audit_events_event_id_seq TO ai_equity_preview_runtime;

COMMIT;
