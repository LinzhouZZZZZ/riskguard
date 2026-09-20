--
-- PostgreSQL database dump
--

\restrict n0vRGctKrV7gep7rwFbxxm8h7CAhx3ex1Ma11Rf7KOLVe6F2vc5KzqbyTIYczsF

-- Dumped from database version 17.11
-- Dumped by pg_dump version 17.11

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: action_outbox; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.action_outbox (
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    decision_id character varying(36) NOT NULL,
    event_key character varying(128) NOT NULL,
    status character varying(16) NOT NULL,
    payload jsonb NOT NULL,
    attempts integer NOT NULL,
    next_attempt_at timestamp with time zone NOT NULL,
    delivered_at timestamp with time zone,
    last_error character varying(1000),
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT action_outbox_attempts_check CHECK ((attempts >= 0)),
    CONSTRAINT action_outbox_status_check CHECK (((status)::text = ANY ((ARRAY['PENDING'::character varying, 'DELIVERED'::character varying, 'FAILED'::character varying, 'DEAD'::character varying])::text[])))
);


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_logs (
    actor character varying(80) NOT NULL,
    action character varying(80) NOT NULL,
    entity_id character varying(128) NOT NULL,
    detail jsonb NOT NULL,
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL
);


--
-- Name: backtest_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.backtest_runs (
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    strategy_id character varying(36) NOT NULL,
    actor_id character varying(36) NOT NULL,
    start_at timestamp with time zone NOT NULL,
    end_at timestamp with time zone NOT NULL,
    result jsonb NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL
);


--
-- Name: case_activities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.case_activities (
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    case_id character varying(36) NOT NULL,
    actor_id character varying(36) NOT NULL,
    action character varying(32) NOT NULL,
    detail jsonb NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL
);


--
-- Name: cases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cases (
    decision_id character varying(36) NOT NULL,
    status character varying(16) NOT NULL,
    resolution character varying(32),
    reason character varying(2000),
    resolved_at timestamp with time zone,
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    assigned_to character varying(36),
    priority character varying(12) DEFAULT 'NORMAL'::character varying NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT cases_status_check CHECK (((status)::text = ANY ((ARRAY['OPEN'::character varying, 'ASSIGNED'::character varying, 'IN_REVIEW'::character varying, 'ESCALATED'::character varying, 'RESOLVED'::character varying, 'CLOSED'::character varying])::text[])))
);


--
-- Name: customers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.customers (
    id character varying(128) NOT NULL,
    country character varying(2) NOT NULL,
    registered_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL
);


--
-- Name: decisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.decisions (
    event_id character varying(36) NOT NULL,
    strategy_id character varying(36) NOT NULL,
    outcome character varying(20) NOT NULL,
    score integer NOT NULL,
    actions jsonb NOT NULL,
    reason character varying(500) NOT NULL,
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT decisions_outcome_check CHECK (((outcome)::text = ANY ((ARRAY['ALLOW'::character varying, 'REVIEW'::character varying, 'BLOCK'::character varying, 'CHALLENGE'::character varying, 'LIMIT'::character varying, 'REQUIRE_MFA'::character varying])::text[]))),
    CONSTRAINT decisions_score_check CHECK (((score >= 0) AND (score <= 100)))
);


--
-- Name: events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.events (
    external_id character varying(128) NOT NULL,
    event_type character varying(32) NOT NULL,
    customer_id character varying(128) NOT NULL,
    occurred_at timestamp with time zone NOT NULL,
    device_id character varying(128),
    ip_address character varying(45),
    country character varying(2),
    payload jsonb NOT NULL,
    fingerprint character varying(64) NOT NULL,
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT events_event_type_check CHECK (((event_type)::text = ANY ((ARRAY['PAYMENT_CREATED'::character varying, 'LOGIN_ATTEMPT'::character varying, 'USER_REGISTERED'::character varying, 'PAYMENT_FAILED'::character varying, 'PASSWORD_RESET'::character varying, 'COUPON_CLAIMED'::character varying])::text[])))
);


--
-- Name: feature_definitions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.feature_definitions (
    name character varying(80) NOT NULL,
    data_type character varying(20) NOT NULL,
    description character varying(500) NOT NULL,
    version integer NOT NULL
);


--
-- Name: feature_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.feature_snapshots (
    event_id character varying(36) NOT NULL,
    "values" jsonb NOT NULL,
    definition_versions jsonb NOT NULL,
    calculated_at timestamp with time zone NOT NULL
);


--
-- Name: fraud_label_revisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fraud_label_revisions (
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) NOT NULL,
    label_id character varying(36) NOT NULL,
    event_id character varying(36) NOT NULL,
    revision integer NOT NULL,
    label character varying(16) NOT NULL,
    source character varying(32) NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    actor_id character varying(36),
    loss_amount_base numeric(30,6),
    reason character varying(2000) NOT NULL,
    CONSTRAINT fraud_label_revisions_label_check CHECK (((label)::text = ANY ((ARRAY['FRAUD'::character varying, 'LEGITIMATE'::character varying])::text[]))),
    CONSTRAINT fraud_label_revisions_loss_amount_base_check CHECK (((loss_amount_base IS NULL) OR (loss_amount_base >= (0)::numeric))),
    CONSTRAINT fraud_label_revisions_source_check CHECK (((source)::text = ANY ((ARRAY['CASE'::character varying, 'CHARGEBACK'::character varying, 'CUSTOMER_REPORT'::character varying, 'MANUAL'::character varying, 'IMPORT'::character varying])::text[])))
);


--
-- Name: fraud_labels; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fraud_labels (
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    event_id character varying(36) NOT NULL,
    label character varying(16) NOT NULL,
    source character varying(32) NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    actor_id character varying(36),
    loss_amount_base numeric(30,6),
    reason character varying(2000) NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    current_revision integer DEFAULT 1 NOT NULL,
    CONSTRAINT fraud_labels_label_check CHECK (((label)::text = ANY ((ARRAY['FRAUD'::character varying, 'LEGITIMATE'::character varying])::text[]))),
    CONSTRAINT fraud_labels_loss_amount_base_check CHECK (((loss_amount_base IS NULL) OR (loss_amount_base >= (0)::numeric))),
    CONSTRAINT fraud_labels_source_check CHECK (((source)::text = ANY ((ARRAY['CASE'::character varying, 'CHARGEBACK'::character varying, 'CUSTOMER_REPORT'::character varying, 'MANUAL'::character varying, 'IMPORT'::character varying])::text[])))
);


--
-- Name: fx_rates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fx_rates (
    base_currency character varying(3) NOT NULL,
    currency character varying(3) NOT NULL,
    rate numeric(30,12) NOT NULL,
    effective_at timestamp with time zone NOT NULL,
    source character varying(80) NOT NULL,
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT fx_rates_rate_check CHECK ((rate > (0)::numeric))
);


--
-- Name: integration_credentials; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.integration_credentials (
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) NOT NULL,
    name character varying(100) NOT NULL,
    key_prefix character varying(20) NOT NULL,
    key_hash character varying(64) NOT NULL,
    enabled boolean NOT NULL,
    expires_at timestamp with time zone,
    last_used_at timestamp with time zone,
    created_by character varying(36)
);


--
-- Name: list_entries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.list_entries (
    entity_type character varying(16) NOT NULL,
    value character varying(128) NOT NULL,
    reason character varying(1000) NOT NULL,
    expires_at timestamp with time zone,
    enabled boolean NOT NULL,
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT list_entries_entity_type_check CHECK (((entity_type)::text = ANY ((ARRAY['customer'::character varying, 'device'::character varying, 'ip'::character varying])::text[])))
);


--
-- Name: organisations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.organisations (
    id character varying(36) NOT NULL,
    slug character varying(80) NOT NULL,
    name character varying(120) NOT NULL,
    enabled boolean NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: rule_evaluations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rule_evaluations (
    decision_id character varying(36) NOT NULL,
    rule_id character varying(36) NOT NULL,
    matched boolean NOT NULL,
    evidence jsonb NOT NULL
);


--
-- Name: rule_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rule_versions (
    key character varying(80) NOT NULL,
    version integer NOT NULL,
    event_type character varying(32) NOT NULL,
    kind character varying(16) NOT NULL,
    condition jsonb NOT NULL,
    weight integer NOT NULL,
    outcome character varying(20),
    priority integer NOT NULL,
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT rule_versions_kind_check CHECK (((kind)::text = ANY ((ARRAY['SCORE'::character varying, 'DECISION'::character varying, 'ACTION'::character varying])::text[]))),
    CONSTRAINT rule_versions_version_check CHECK ((version > 0)),
    CONSTRAINT rule_versions_weight_check CHECK (((weight >= 0) AND (weight <= 100)))
);


--
-- Name: strategy_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.strategy_rules (
    strategy_id character varying(36) NOT NULL,
    rule_id character varying(36) NOT NULL
);


--
-- Name: strategy_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.strategy_versions (
    key character varying(80) NOT NULL,
    version integer NOT NULL,
    event_type character varying(32) NOT NULL,
    status character varying(16) NOT NULL,
    review_threshold integer NOT NULL,
    block_threshold integer NOT NULL,
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    requested_by character varying(36),
    requested_at timestamp with time zone,
    approved_by character varying(36),
    approved_at timestamp with time zone,
    approval_note character varying(1000),
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT strategy_versions_check CHECK (((review_threshold > 0) AND (block_threshold > review_threshold) AND (block_threshold <= 100))),
    CONSTRAINT strategy_versions_status_check CHECK (((status)::text = ANY ((ARRAY['DRAFT'::character varying, 'TESTING'::character varying, 'APPROVAL_PENDING'::character varying, 'APPROVED'::character varying, 'ACTIVE'::character varying, 'DISABLED'::character varying, 'ARCHIVED'::character varying])::text[]))),
    CONSTRAINT strategy_versions_version_check CHECK ((version > 0))
);


--
-- Name: user_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_sessions (
    token_hash character varying(64) NOT NULL,
    user_id character varying(36) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked boolean NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    username character varying(80) NOT NULL,
    display_name character varying(100) NOT NULL,
    password_hash character varying(512) NOT NULL,
    role character varying(16) NOT NULL,
    enabled boolean NOT NULL,
    organisation_id character varying(36) DEFAULT '00000000-0000-0000-0000-000000000001'::character varying NOT NULL,
    CONSTRAINT users_role_check CHECK (((role)::text = ANY ((ARRAY['ADMIN'::character varying, 'MANAGER'::character varying, 'ANALYST'::character varying])::text[])))
);


--
-- Name: webhook_endpoints; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.webhook_endpoints (
    id character varying(36) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    organisation_id character varying(36) NOT NULL,
    url character varying(2048) NOT NULL,
    secret_ciphertext text NOT NULL,
    enabled boolean NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    updated_by character varying(36)
);


--
-- Name: action_outbox action_outbox_decision_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_outbox
    ADD CONSTRAINT action_outbox_decision_id_key UNIQUE (decision_id);


--
-- Name: action_outbox action_outbox_event_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_outbox
    ADD CONSTRAINT action_outbox_event_key_key UNIQUE (event_key);


--
-- Name: action_outbox action_outbox_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_outbox
    ADD CONSTRAINT action_outbox_pkey PRIMARY KEY (id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: audit_logs audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_pkey PRIMARY KEY (id);


--
-- Name: backtest_runs backtest_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.backtest_runs
    ADD CONSTRAINT backtest_runs_pkey PRIMARY KEY (id);


--
-- Name: case_activities case_activities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.case_activities
    ADD CONSTRAINT case_activities_pkey PRIMARY KEY (id);


--
-- Name: cases cases_decision_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cases
    ADD CONSTRAINT cases_decision_id_key UNIQUE (decision_id);


--
-- Name: cases cases_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cases
    ADD CONSTRAINT cases_pkey PRIMARY KEY (id);


--
-- Name: customers customers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.customers
    ADD CONSTRAINT customers_pkey PRIMARY KEY (organisation_id, id);


--
-- Name: decisions decisions_event_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisions
    ADD CONSTRAINT decisions_event_id_key UNIQUE (event_id);


--
-- Name: decisions decisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisions
    ADD CONSTRAINT decisions_pkey PRIMARY KEY (id);


--
-- Name: events events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT events_pkey PRIMARY KEY (id);


--
-- Name: feature_definitions feature_definitions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.feature_definitions
    ADD CONSTRAINT feature_definitions_pkey PRIMARY KEY (name);


--
-- Name: feature_snapshots feature_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.feature_snapshots
    ADD CONSTRAINT feature_snapshots_pkey PRIMARY KEY (event_id);


--
-- Name: fraud_label_revisions fraud_label_revisions_label_id_revision_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_label_revisions
    ADD CONSTRAINT fraud_label_revisions_label_id_revision_key UNIQUE (label_id, revision);


--
-- Name: fraud_label_revisions fraud_label_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_label_revisions
    ADD CONSTRAINT fraud_label_revisions_pkey PRIMARY KEY (id);


--
-- Name: fraud_labels fraud_labels_event_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_labels
    ADD CONSTRAINT fraud_labels_event_id_key UNIQUE (event_id);


--
-- Name: fraud_labels fraud_labels_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_labels
    ADD CONSTRAINT fraud_labels_pkey PRIMARY KEY (id);


--
-- Name: fx_rates fx_rates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fx_rates
    ADD CONSTRAINT fx_rates_pkey PRIMARY KEY (id);


--
-- Name: integration_credentials integration_credentials_key_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_credentials
    ADD CONSTRAINT integration_credentials_key_hash_key UNIQUE (key_hash);


--
-- Name: integration_credentials integration_credentials_organisation_id_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_credentials
    ADD CONSTRAINT integration_credentials_organisation_id_name_key UNIQUE (organisation_id, name);


--
-- Name: integration_credentials integration_credentials_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_credentials
    ADD CONSTRAINT integration_credentials_pkey PRIMARY KEY (id);


--
-- Name: list_entries list_entries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.list_entries
    ADD CONSTRAINT list_entries_pkey PRIMARY KEY (id);


--
-- Name: organisations organisations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organisations
    ADD CONSTRAINT organisations_pkey PRIMARY KEY (id);


--
-- Name: organisations organisations_slug_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organisations
    ADD CONSTRAINT organisations_slug_key UNIQUE (slug);


--
-- Name: rule_evaluations rule_evaluations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rule_evaluations
    ADD CONSTRAINT rule_evaluations_pkey PRIMARY KEY (decision_id, rule_id);


--
-- Name: rule_versions rule_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rule_versions
    ADD CONSTRAINT rule_versions_pkey PRIMARY KEY (id);


--
-- Name: strategy_rules strategy_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strategy_rules
    ADD CONSTRAINT strategy_rules_pkey PRIMARY KEY (strategy_id, rule_id);


--
-- Name: strategy_versions strategy_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strategy_versions
    ADD CONSTRAINT strategy_versions_pkey PRIMARY KEY (id);


--
-- Name: events uq_event_org_external; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT uq_event_org_external UNIQUE (organisation_id, external_id);


--
-- Name: fx_rates uq_fx_org_pair_time; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fx_rates
    ADD CONSTRAINT uq_fx_org_pair_time UNIQUE (organisation_id, base_currency, currency, effective_at);


--
-- Name: list_entries uq_list_org_entity_value; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.list_entries
    ADD CONSTRAINT uq_list_org_entity_value UNIQUE (organisation_id, entity_type, value);


--
-- Name: rule_versions uq_rule_org_key_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rule_versions
    ADD CONSTRAINT uq_rule_org_key_version UNIQUE (organisation_id, key, version);


--
-- Name: strategy_versions uq_strategy_org_key_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strategy_versions
    ADD CONSTRAINT uq_strategy_org_key_version UNIQUE (organisation_id, key, version);


--
-- Name: user_sessions user_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_sessions
    ADD CONSTRAINT user_sessions_pkey PRIMARY KEY (token_hash);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: webhook_endpoints webhook_endpoints_organisation_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints
    ADD CONSTRAINT webhook_endpoints_organisation_id_key UNIQUE (organisation_id);


--
-- Name: webhook_endpoints webhook_endpoints_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints
    ADD CONSTRAINT webhook_endpoints_pkey PRIMARY KEY (id);


--
-- Name: ix_action_outbox_delivery; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_action_outbox_delivery ON public.action_outbox USING btree (status, next_attempt_at);


--
-- Name: ix_action_outbox_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_action_outbox_organisation_id ON public.action_outbox USING btree (organisation_id);


--
-- Name: ix_audit_logs_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_audit_logs_organisation_id ON public.audit_logs USING btree (organisation_id);


--
-- Name: ix_backtest_runs_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_backtest_runs_organisation_id ON public.backtest_runs USING btree (organisation_id);


--
-- Name: ix_case_activities_case_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_case_activities_case_id ON public.case_activities USING btree (case_id);


--
-- Name: ix_case_activities_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_case_activities_organisation_id ON public.case_activities USING btree (organisation_id);


--
-- Name: ix_cases_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_cases_organisation_id ON public.cases USING btree (organisation_id);


--
-- Name: ix_customers_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_customers_organisation_id ON public.customers USING btree (organisation_id);


--
-- Name: ix_decisions_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_decisions_organisation_id ON public.decisions USING btree (organisation_id);


--
-- Name: ix_event_customer_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_event_customer_time ON public.events USING btree (organisation_id, customer_id, occurred_at);


--
-- Name: ix_event_device_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_event_device_time ON public.events USING btree (organisation_id, device_id, occurred_at);


--
-- Name: ix_event_ip_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_event_ip_time ON public.events USING btree (organisation_id, ip_address, occurred_at);


--
-- Name: ix_events_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_events_organisation_id ON public.events USING btree (organisation_id);


--
-- Name: ix_fraud_label_observed; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_fraud_label_observed ON public.fraud_labels USING btree (observed_at);


--
-- Name: ix_fraud_label_revisions_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_fraud_label_revisions_organisation_id ON public.fraud_label_revisions USING btree (organisation_id);


--
-- Name: ix_fraud_labels_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_fraud_labels_organisation_id ON public.fraud_labels USING btree (organisation_id);


--
-- Name: ix_fx_rate_lookup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_fx_rate_lookup ON public.fx_rates USING btree (organisation_id, base_currency, currency, effective_at);


--
-- Name: ix_fx_rates_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_fx_rates_organisation_id ON public.fx_rates USING btree (organisation_id);


--
-- Name: ix_integration_credentials_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_integration_credentials_organisation_id ON public.integration_credentials USING btree (organisation_id);


--
-- Name: ix_list_entries_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_list_entries_organisation_id ON public.list_entries USING btree (organisation_id);


--
-- Name: ix_rule_versions_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_rule_versions_organisation_id ON public.rule_versions USING btree (organisation_id);


--
-- Name: ix_strategy_versions_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_strategy_versions_organisation_id ON public.strategy_versions USING btree (organisation_id);


--
-- Name: ix_user_sessions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_sessions_user_id ON public.user_sessions USING btree (user_id);


--
-- Name: ix_users_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_users_organisation_id ON public.users USING btree (organisation_id);


--
-- Name: ix_webhook_endpoints_organisation_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_webhook_endpoints_organisation_id ON public.webhook_endpoints USING btree (organisation_id);


--
-- Name: uq_active_strategy_event; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_active_strategy_event ON public.strategy_versions USING btree (organisation_id, event_type) WHERE ((status)::text = 'ACTIVE'::text);


--
-- Name: action_outbox action_outbox_decision_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_outbox
    ADD CONSTRAINT action_outbox_decision_id_fkey FOREIGN KEY (decision_id) REFERENCES public.decisions(id);


--
-- Name: action_outbox action_outbox_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_outbox
    ADD CONSTRAINT action_outbox_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: audit_logs audit_logs_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: backtest_runs backtest_runs_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.backtest_runs
    ADD CONSTRAINT backtest_runs_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id);


--
-- Name: backtest_runs backtest_runs_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.backtest_runs
    ADD CONSTRAINT backtest_runs_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: backtest_runs backtest_runs_strategy_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.backtest_runs
    ADD CONSTRAINT backtest_runs_strategy_id_fkey FOREIGN KEY (strategy_id) REFERENCES public.strategy_versions(id);


--
-- Name: case_activities case_activities_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.case_activities
    ADD CONSTRAINT case_activities_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id);


--
-- Name: case_activities case_activities_case_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.case_activities
    ADD CONSTRAINT case_activities_case_id_fkey FOREIGN KEY (case_id) REFERENCES public.cases(id);


--
-- Name: case_activities case_activities_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.case_activities
    ADD CONSTRAINT case_activities_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: cases cases_assigned_to_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cases
    ADD CONSTRAINT cases_assigned_to_fkey FOREIGN KEY (assigned_to) REFERENCES public.users(id);


--
-- Name: cases cases_decision_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cases
    ADD CONSTRAINT cases_decision_id_fkey FOREIGN KEY (decision_id) REFERENCES public.decisions(id);


--
-- Name: cases cases_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cases
    ADD CONSTRAINT cases_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: customers customers_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.customers
    ADD CONSTRAINT customers_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: decisions decisions_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisions
    ADD CONSTRAINT decisions_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.events(id);


--
-- Name: decisions decisions_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisions
    ADD CONSTRAINT decisions_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: decisions decisions_strategy_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisions
    ADD CONSTRAINT decisions_strategy_id_fkey FOREIGN KEY (strategy_id) REFERENCES public.strategy_versions(id);


--
-- Name: events events_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT events_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: feature_snapshots feature_snapshots_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.feature_snapshots
    ADD CONSTRAINT feature_snapshots_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.events(id);


--
-- Name: events fk_events_org_customer; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT fk_events_org_customer FOREIGN KEY (organisation_id, customer_id) REFERENCES public.customers(organisation_id, id);


--
-- Name: fraud_label_revisions fraud_label_revisions_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_label_revisions
    ADD CONSTRAINT fraud_label_revisions_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id);


--
-- Name: fraud_label_revisions fraud_label_revisions_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_label_revisions
    ADD CONSTRAINT fraud_label_revisions_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.events(id);


--
-- Name: fraud_label_revisions fraud_label_revisions_label_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_label_revisions
    ADD CONSTRAINT fraud_label_revisions_label_id_fkey FOREIGN KEY (label_id) REFERENCES public.fraud_labels(id);


--
-- Name: fraud_label_revisions fraud_label_revisions_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_label_revisions
    ADD CONSTRAINT fraud_label_revisions_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: fraud_labels fraud_labels_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_labels
    ADD CONSTRAINT fraud_labels_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id);


--
-- Name: fraud_labels fraud_labels_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_labels
    ADD CONSTRAINT fraud_labels_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.events(id);


--
-- Name: fraud_labels fraud_labels_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fraud_labels
    ADD CONSTRAINT fraud_labels_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: fx_rates fx_rates_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fx_rates
    ADD CONSTRAINT fx_rates_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: integration_credentials integration_credentials_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_credentials
    ADD CONSTRAINT integration_credentials_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: integration_credentials integration_credentials_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.integration_credentials
    ADD CONSTRAINT integration_credentials_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: list_entries list_entries_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.list_entries
    ADD CONSTRAINT list_entries_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: rule_evaluations rule_evaluations_decision_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rule_evaluations
    ADD CONSTRAINT rule_evaluations_decision_id_fkey FOREIGN KEY (decision_id) REFERENCES public.decisions(id);


--
-- Name: rule_evaluations rule_evaluations_rule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rule_evaluations
    ADD CONSTRAINT rule_evaluations_rule_id_fkey FOREIGN KEY (rule_id) REFERENCES public.rule_versions(id);


--
-- Name: rule_versions rule_versions_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rule_versions
    ADD CONSTRAINT rule_versions_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: strategy_rules strategy_rules_rule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strategy_rules
    ADD CONSTRAINT strategy_rules_rule_id_fkey FOREIGN KEY (rule_id) REFERENCES public.rule_versions(id);


--
-- Name: strategy_rules strategy_rules_strategy_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strategy_rules
    ADD CONSTRAINT strategy_rules_strategy_id_fkey FOREIGN KEY (strategy_id) REFERENCES public.strategy_versions(id);


--
-- Name: strategy_versions strategy_versions_approved_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strategy_versions
    ADD CONSTRAINT strategy_versions_approved_by_fkey FOREIGN KEY (approved_by) REFERENCES public.users(id);


--
-- Name: strategy_versions strategy_versions_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strategy_versions
    ADD CONSTRAINT strategy_versions_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: strategy_versions strategy_versions_requested_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.strategy_versions
    ADD CONSTRAINT strategy_versions_requested_by_fkey FOREIGN KEY (requested_by) REFERENCES public.users(id);


--
-- Name: user_sessions user_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_sessions
    ADD CONSTRAINT user_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: users users_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: webhook_endpoints webhook_endpoints_organisation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints
    ADD CONSTRAINT webhook_endpoints_organisation_id_fkey FOREIGN KEY (organisation_id) REFERENCES public.organisations(id);


--
-- Name: webhook_endpoints webhook_endpoints_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints
    ADD CONSTRAINT webhook_endpoints_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: action_outbox; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.action_outbox ENABLE ROW LEVEL SECURITY;

--
-- Name: action_outbox action_outbox_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY action_outbox_organisation_isolation ON public.action_outbox USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: audit_logs; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

--
-- Name: audit_logs audit_logs_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY audit_logs_organisation_isolation ON public.audit_logs USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: backtest_runs; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.backtest_runs ENABLE ROW LEVEL SECURITY;

--
-- Name: backtest_runs backtest_runs_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY backtest_runs_organisation_isolation ON public.backtest_runs USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: case_activities; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.case_activities ENABLE ROW LEVEL SECURITY;

--
-- Name: case_activities case_activities_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY case_activities_organisation_isolation ON public.case_activities USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: cases; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.cases ENABLE ROW LEVEL SECURITY;

--
-- Name: cases cases_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY cases_organisation_isolation ON public.cases USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: customers; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.customers ENABLE ROW LEVEL SECURITY;

--
-- Name: customers customers_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY customers_organisation_isolation ON public.customers USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: decisions; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.decisions ENABLE ROW LEVEL SECURITY;

--
-- Name: decisions decisions_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY decisions_organisation_isolation ON public.decisions USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: events; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.events ENABLE ROW LEVEL SECURITY;

--
-- Name: events events_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY events_organisation_isolation ON public.events USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: fraud_label_revisions; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.fraud_label_revisions ENABLE ROW LEVEL SECURITY;

--
-- Name: fraud_label_revisions fraud_label_revisions_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY fraud_label_revisions_organisation_isolation ON public.fraud_label_revisions USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: fraud_labels; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.fraud_labels ENABLE ROW LEVEL SECURITY;

--
-- Name: fraud_labels fraud_labels_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY fraud_labels_organisation_isolation ON public.fraud_labels USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: fx_rates; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.fx_rates ENABLE ROW LEVEL SECURITY;

--
-- Name: fx_rates fx_rates_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY fx_rates_organisation_isolation ON public.fx_rates USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: integration_credentials; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.integration_credentials ENABLE ROW LEVEL SECURITY;

--
-- Name: integration_credentials integration_credentials_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY integration_credentials_organisation_isolation ON public.integration_credentials USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: list_entries; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.list_entries ENABLE ROW LEVEL SECURITY;

--
-- Name: list_entries list_entries_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY list_entries_organisation_isolation ON public.list_entries USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: rule_versions; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.rule_versions ENABLE ROW LEVEL SECURITY;

--
-- Name: rule_versions rule_versions_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY rule_versions_organisation_isolation ON public.rule_versions USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: strategy_versions; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.strategy_versions ENABLE ROW LEVEL SECURITY;

--
-- Name: strategy_versions strategy_versions_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY strategy_versions_organisation_isolation ON public.strategy_versions USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: users; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;

--
-- Name: users users_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY users_organisation_isolation ON public.users USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- Name: webhook_endpoints; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.webhook_endpoints ENABLE ROW LEVEL SECURITY;

--
-- Name: webhook_endpoints webhook_endpoints_organisation_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY webhook_endpoints_organisation_isolation ON public.webhook_endpoints USING (((organisation_id)::text = current_setting('app.current_organisation'::text, true))) WITH CHECK (((organisation_id)::text = current_setting('app.current_organisation'::text, true)));


--
-- PostgreSQL database dump complete
--

\unrestrict n0vRGctKrV7gep7rwFbxxm8h7CAhx3ex1Ma11Rf7KOLVe6F2vc5KzqbyTIYczsF
