-- Additive TSFA object manifest and active-version pointer schema.
-- Apply only through the reviewed migration workflow on a disposable Preview branch.
BEGIN;

CREATE TABLE IF NOT EXISTS public.tsfa_dataset_manifests (
    owner_id text NOT NULL CHECK (owner_id ~ '^[0-9a-f]{64}$'),
    market text NOT NULL CHECK (market IN ('indonesia','us')),
    ticker text NOT NULL CHECK (ticker ~ '^[A-Z0-9.^_-]{1,32}$'),
    version_id text NOT NULL CHECK (version_id ~ '^V[0-9]{4,}$'),
    object_key text NOT NULL UNIQUE,
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    byte_length bigint NOT NULL CHECK (byte_length >= 0),
    content_type text NOT NULL,
    schema_version integer NOT NULL CHECK (schema_version > 0),
    created_at timestamptz NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (owner_id, market, ticker, version_id)
);

CREATE TABLE IF NOT EXISTS public.tsfa_dataset_heads (
    owner_id text NOT NULL CHECK (owner_id ~ '^[0-9a-f]{64}$'),
    market text NOT NULL CHECK (market IN ('indonesia','us')),
    ticker text NOT NULL CHECK (ticker ~ '^[A-Z0-9.^_-]{1,32}$'),
    active_version text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, market, ticker),
    FOREIGN KEY (owner_id, market, ticker, active_version)
      REFERENCES public.tsfa_dataset_manifests(owner_id, market, ticker, version_id)
);

CREATE TABLE IF NOT EXISTS public.tsfa_dataset_events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id text NOT NULL CHECK (owner_id ~ '^[0-9a-f]{64}$'),
    market text NOT NULL CHECK (market IN ('indonesia','us')),
    ticker text NOT NULL CHECK (ticker ~ '^[A-Z0-9.^_-]{1,32}$'),
    version_id text NOT NULL CHECK (version_id ~ '^V[0-9]{4,}$'),
    event_type text NOT NULL CHECK (event_type IN ('PUBLISH','ROLLBACK')),
    object_key text NOT NULL,
    content_sha256 text,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (owner_id, market, ticker, version_id)
      REFERENCES public.tsfa_dataset_manifests(owner_id, market, ticker, version_id)
);

ALTER TABLE public.tsfa_dataset_manifests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tsfa_dataset_manifests FORCE ROW LEVEL SECURITY;
ALTER TABLE public.tsfa_dataset_heads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tsfa_dataset_heads FORCE ROW LEVEL SECURITY;
ALTER TABLE public.tsfa_dataset_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tsfa_dataset_events FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tsfa_manifest_owner ON public.tsfa_dataset_manifests;
CREATE POLICY tsfa_manifest_owner ON public.tsfa_dataset_manifests
  FOR ALL TO ai_equity_preview_runtime
  USING (owner_id = NULLIF(current_setting('app.current_owner_id', true), ''))
  WITH CHECK (owner_id = NULLIF(current_setting('app.current_owner_id', true), ''));

DROP POLICY IF EXISTS tsfa_head_owner ON public.tsfa_dataset_heads;
CREATE POLICY tsfa_head_owner ON public.tsfa_dataset_heads
  FOR ALL TO ai_equity_preview_runtime
  USING (owner_id = NULLIF(current_setting('app.current_owner_id', true), ''))
  WITH CHECK (owner_id = NULLIF(current_setting('app.current_owner_id', true), ''));

DROP POLICY IF EXISTS tsfa_event_owner ON public.tsfa_dataset_events;
CREATE POLICY tsfa_event_owner ON public.tsfa_dataset_events
  FOR ALL TO ai_equity_preview_runtime
  USING (owner_id = NULLIF(current_setting('app.current_owner_id', true), ''))
  WITH CHECK (owner_id = NULLIF(current_setting('app.current_owner_id', true), ''));

GRANT SELECT, INSERT ON public.tsfa_dataset_manifests TO ai_equity_preview_runtime;
GRANT SELECT, INSERT, UPDATE ON public.tsfa_dataset_heads TO ai_equity_preview_runtime;
GRANT SELECT, INSERT ON public.tsfa_dataset_events TO ai_equity_preview_runtime;
GRANT USAGE, SELECT ON SEQUENCE public.tsfa_dataset_events_event_id_seq TO ai_equity_preview_runtime;

COMMIT;
