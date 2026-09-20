-- RiskGuard reference schema. Apply changes through Alembic; do not run this file against an existing database.

CREATE TABLE audit_logs (
	actor VARCHAR(80) NOT NULL,
	action VARCHAR(80) NOT NULL,
	entity_id VARCHAR(128) NOT NULL,
	detail JSONB NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE customers (
	id VARCHAR(128) NOT NULL,
	country VARCHAR(2) NOT NULL,
	registered_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE feature_definitions (
	name VARCHAR(80) NOT NULL,
	data_type VARCHAR(20) NOT NULL,
	description VARCHAR(500) NOT NULL,
	version INTEGER NOT NULL,
	PRIMARY KEY (name)
);

CREATE TABLE fx_rates (
	base_currency VARCHAR(3) NOT NULL,
	currency VARCHAR(3) NOT NULL,
	rate NUMERIC(30, 12) NOT NULL,
	effective_at TIMESTAMP WITH TIME ZONE NOT NULL,
	source VARCHAR(80) NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (base_currency, currency, effective_at),
	CHECK (rate > 0)
);

CREATE INDEX ix_fx_rate_lookup ON fx_rates (base_currency, currency, effective_at);

CREATE TABLE list_entries (
	entity_type VARCHAR(16) NOT NULL,
	value VARCHAR(128) NOT NULL,
	reason VARCHAR(1000) NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE,
	enabled BOOLEAN NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (entity_type, value),
	CHECK (entity_type IN ('customer','device','ip'))
);

CREATE TABLE rule_versions (
	key VARCHAR(80) NOT NULL,
	version INTEGER NOT NULL,
	event_type VARCHAR(32) NOT NULL,
	kind VARCHAR(16) NOT NULL,
	condition JSONB NOT NULL,
	weight INTEGER NOT NULL,
	outcome VARCHAR(20),
	priority INTEGER NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (key, version),
	CHECK (version > 0),
	CHECK (weight >= 0 AND weight <= 100),
	CHECK (kind IN ('SCORE','DECISION','ACTION'))
);

CREATE TABLE users (
	username VARCHAR(80) NOT NULL,
	display_name VARCHAR(100) NOT NULL,
	password_hash VARCHAR(512) NOT NULL,
	role VARCHAR(16) NOT NULL,
	enabled BOOLEAN NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CHECK (role IN ('ADMIN','MANAGER','ANALYST')),
	UNIQUE (username)
);

CREATE TABLE events (
	external_id VARCHAR(128) NOT NULL,
	event_type VARCHAR(32) NOT NULL,
	customer_id VARCHAR(128) NOT NULL,
	occurred_at TIMESTAMP WITH TIME ZONE NOT NULL,
	device_id VARCHAR(128),
	ip_address VARCHAR(45),
	country VARCHAR(2),
	payload JSONB NOT NULL,
	fingerprint VARCHAR(64) NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CHECK (event_type IN ('PAYMENT_CREATED','LOGIN_ATTEMPT','USER_REGISTERED','PAYMENT_FAILED','PASSWORD_RESET','COUPON_CLAIMED')),
	UNIQUE (external_id),
	FOREIGN KEY(customer_id) REFERENCES customers (id)
);

CREATE INDEX ix_event_device_time ON events (device_id, occurred_at);

CREATE INDEX ix_event_ip_time ON events (ip_address, occurred_at);

CREATE INDEX ix_event_customer_time ON events (customer_id, occurred_at);

CREATE TABLE strategy_versions (
	key VARCHAR(80) NOT NULL,
	version INTEGER NOT NULL,
	event_type VARCHAR(32) NOT NULL,
	status VARCHAR(16) NOT NULL,
	review_threshold INTEGER NOT NULL,
	block_threshold INTEGER NOT NULL,
	requested_by VARCHAR(36),
	requested_at TIMESTAMP WITH TIME ZONE,
	approved_by VARCHAR(36),
	approved_at TIMESTAMP WITH TIME ZONE,
	approval_note VARCHAR(1000),
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (key, version),
	CHECK (version > 0),
	CHECK (status IN ('DRAFT','TESTING','APPROVAL_PENDING','APPROVED','ACTIVE','DISABLED','ARCHIVED')),
	CHECK (review_threshold > 0 AND block_threshold > review_threshold AND block_threshold <= 100),
	FOREIGN KEY(requested_by) REFERENCES users (id),
	FOREIGN KEY(approved_by) REFERENCES users (id)
);

CREATE UNIQUE INDEX uq_active_strategy_event ON strategy_versions (event_type) WHERE status = 'ACTIVE';

CREATE TABLE user_sessions (
	token_hash VARCHAR(64) NOT NULL,
	user_id VARCHAR(36) NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	revoked BOOLEAN NOT NULL,
	PRIMARY KEY (token_hash),
	FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id);

CREATE TABLE backtest_runs (
	strategy_id VARCHAR(36) NOT NULL,
	actor_id VARCHAR(36) NOT NULL,
	start_at TIMESTAMP WITH TIME ZONE NOT NULL,
	end_at TIMESTAMP WITH TIME ZONE NOT NULL,
	result JSONB NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(strategy_id) REFERENCES strategy_versions (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE TABLE decisions (
	event_id VARCHAR(36) NOT NULL,
	strategy_id VARCHAR(36) NOT NULL,
	outcome VARCHAR(20) NOT NULL,
	score INTEGER NOT NULL,
	actions JSONB NOT NULL,
	reason VARCHAR(500) NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CHECK (score BETWEEN 0 AND 100),
	CHECK (outcome IN ('ALLOW','REVIEW','BLOCK','CHALLENGE','LIMIT','REQUIRE_MFA')),
	UNIQUE (event_id),
	FOREIGN KEY(event_id) REFERENCES events (id),
	FOREIGN KEY(strategy_id) REFERENCES strategy_versions (id)
);

CREATE TABLE feature_snapshots (
	event_id VARCHAR(36) NOT NULL,
	values JSONB NOT NULL,
	definition_versions JSONB NOT NULL,
	calculated_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (event_id),
	FOREIGN KEY(event_id) REFERENCES events (id)
);

CREATE TABLE fraud_labels (
	event_id VARCHAR(36) NOT NULL,
	label VARCHAR(16) NOT NULL,
	source VARCHAR(32) NOT NULL,
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
	actor_id VARCHAR(36),
	loss_amount_base NUMERIC(30, 6),
	reason VARCHAR(2000) NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CHECK (label IN ('FRAUD','LEGITIMATE')),
	CHECK (source IN ('CASE','CHARGEBACK','CUSTOMER_REPORT','MANUAL','IMPORT')),
	CHECK (loss_amount_base IS NULL OR loss_amount_base >= 0),
	UNIQUE (event_id),
	FOREIGN KEY(event_id) REFERENCES events (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX ix_fraud_label_observed ON fraud_labels (observed_at);

CREATE TABLE strategy_rules (
	strategy_id VARCHAR(36) NOT NULL,
	rule_id VARCHAR(36) NOT NULL,
	PRIMARY KEY (strategy_id, rule_id),
	FOREIGN KEY(strategy_id) REFERENCES strategy_versions (id),
	FOREIGN KEY(rule_id) REFERENCES rule_versions (id)
);

CREATE TABLE action_outbox (
	decision_id VARCHAR(36) NOT NULL,
	event_key VARCHAR(128) NOT NULL,
	status VARCHAR(16) NOT NULL,
	payload JSONB NOT NULL,
	attempts INTEGER NOT NULL,
	next_attempt_at TIMESTAMP WITH TIME ZONE NOT NULL,
	delivered_at TIMESTAMP WITH TIME ZONE,
	last_error VARCHAR(1000),
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CHECK (status IN ('PENDING','DELIVERED','FAILED')),
	CHECK (attempts >= 0),
	UNIQUE (decision_id),
	FOREIGN KEY(decision_id) REFERENCES decisions (id),
	UNIQUE (event_key)
);

CREATE INDEX ix_action_outbox_delivery ON action_outbox (status, next_attempt_at);

CREATE TABLE cases (
	decision_id VARCHAR(36) NOT NULL,
	status VARCHAR(16) NOT NULL,
	resolution VARCHAR(32),
	reason VARCHAR(2000),
	resolved_at TIMESTAMP WITH TIME ZONE,
	assigned_to VARCHAR(36),
	priority VARCHAR(12) DEFAULT 'NORMAL' NOT NULL,
	revision INTEGER DEFAULT '1' NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CHECK (status IN ('OPEN','ASSIGNED','IN_REVIEW','ESCALATED','RESOLVED','CLOSED')),
	UNIQUE (decision_id),
	FOREIGN KEY(decision_id) REFERENCES decisions (id),
	FOREIGN KEY(assigned_to) REFERENCES users (id)
);

CREATE TABLE rule_evaluations (
	decision_id VARCHAR(36) NOT NULL,
	rule_id VARCHAR(36) NOT NULL,
	matched BOOLEAN NOT NULL,
	evidence JSONB NOT NULL,
	PRIMARY KEY (decision_id, rule_id),
	FOREIGN KEY(decision_id) REFERENCES decisions (id),
	FOREIGN KEY(rule_id) REFERENCES rule_versions (id)
);

CREATE TABLE case_activities (
	case_id VARCHAR(36) NOT NULL,
	actor_id VARCHAR(36) NOT NULL,
	action VARCHAR(32) NOT NULL,
	detail JSONB NOT NULL,
	id VARCHAR(36) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(case_id) REFERENCES cases (id),
	FOREIGN KEY(actor_id) REFERENCES users (id)
);

CREATE INDEX ix_case_activities_case_id ON case_activities (case_id);
