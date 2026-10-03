"""The 12 table definitions (ADR-014).

Only the owning feature's repository.py reads or writes a table (ADR-012). Changes to these
definitions need a matching migration in migrations/; a test checks that the two agree.

DataSF dates are San Francisco wall-clock times with no time zone, so they are stored as
`timestamp without time zone`. Times this app records are `timestamp with time zone`.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

metadata = sa.MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

LEAD_STATUSES = ("Lead", "Waiting", "Hold", "Excluded")
LABEL_SOURCES = ("rules", "claude", "manual")
CUSTOMER_STATUSES = ("Trial", "Active", "Paused", "Cancelled")
LIST_STATUSES = ("Draft", "Ready", "Needs review", "Approved", "Sent", "Skipped")
REPLY_TAGS = (
    "useful",
    "wrong category",
    "too small",
    "outside area",
    "already a customer",
    "other",
)
RUN_STATUSES = ("Running", "OK", "Flagged", "Failed")


def _one_of(column: str, values: tuple[str, ...], nullable: bool = False) -> sa.CheckConstraint:
    condition = sa.column(column).in_(values)
    if nullable:
        condition = sa.or_(sa.column(column).is_(None), condition)
    return sa.CheckConstraint(condition, name=column)


def _recorded_at(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _text_array(name: str) -> sa.Column:
    return sa.Column(name, ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'"))


# --- ingestion -----------------------------------------------------------------------------------

# One row per DataSF permit row, appended and never edited (ADR-018). A permit has one row per
# address; its current version is the newest row with primary_address set. (record_id,
# data_as_of) identifies one version of one row, so pulling the same version twice adds nothing.
permits = sa.Table(
    "permits",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("permit_number", sa.Text, nullable=False),
    sa.Column("record_id", sa.Text, nullable=False),
    sa.Column("primary_address", sa.Boolean, nullable=False),
    sa.Column("permit_type_definition", sa.Text),
    sa.Column("status", sa.Text),
    sa.Column("status_date", sa.DateTime),
    sa.Column("filed_date", sa.DateTime),
    sa.Column("issued_date", sa.DateTime),
    sa.Column("completed_date", sa.DateTime),
    sa.Column("description", sa.Text),
    sa.Column("estimated_cost", sa.Numeric(14, 2)),
    sa.Column("revised_cost", sa.Numeric(14, 2)),
    sa.Column("street_number", sa.Text),
    sa.Column("street_number_suffix", sa.Text),
    sa.Column("street_name", sa.Text),
    sa.Column("street_suffix", sa.Text),
    sa.Column("unit", sa.Text),
    sa.Column("unit_suffix", sa.Text),
    sa.Column("block", sa.Text),
    sa.Column("lot", sa.Text),
    sa.Column("zipcode", sa.Text),
    sa.Column("neighborhood", sa.Text),
    sa.Column("latitude", sa.Float),
    sa.Column("longitude", sa.Float),
    sa.Column("reroof", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("data_as_of", sa.DateTime, nullable=False),
    _recorded_at("pulled_at"),
    sa.UniqueConstraint("record_id", "data_as_of"),
    sa.Index(None, "permit_number"),
    sa.Index(None, "issued_date"),
)

# One row per DataSF contractor contact row, appended and never edited (ADR-018, ADR-019).
# DataSF's id is shared by several contacts on a permit; with pts_agent_id, role and data_as_of
# it identifies one version of one row. There are deliberately no personal-name columns.
contacts = sa.Table(
    "contacts",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("contact_id", sa.BigInteger, nullable=False),
    sa.Column("pts_agent_id", sa.BigInteger, nullable=False),
    sa.Column("permit_number", sa.Text, nullable=False),
    sa.Column("role", sa.Text, nullable=False),
    sa.Column("firm_name", sa.Text),
    sa.Column("firm_address", sa.Text),
    sa.Column("firm_city", sa.Text),
    sa.Column("firm_state", sa.Text),
    sa.Column("firm_zipcode", sa.Text),
    sa.Column("license1", sa.Text),
    sa.Column("license2", sa.Text),
    sa.Column("from_date", sa.DateTime),
    sa.Column("to_date", sa.DateTime),
    sa.Column("data_as_of", sa.DateTime, nullable=False),
    _recorded_at("pulled_at"),
    sa.UniqueConstraint("contact_id", "pts_agent_id", "role", "data_as_of"),
    sa.Index(None, "permit_number"),
)

# The CSLB License Master, replaced by each week's download (ADR-008). Classification codes are
# normalized, e.g. "C-6" to "C6" (ADR-021).
contractors = sa.Table(
    "contractors",
    metadata,
    sa.Column("license_number", sa.Text, primary_key=True),
    sa.Column("business_name", sa.Text, nullable=False),
    sa.Column("phone", sa.Text),
    sa.Column("address", sa.Text),
    sa.Column("city", sa.Text),
    sa.Column("state", sa.Text),
    sa.Column("zipcode", sa.Text),
    sa.Column("business_type", sa.Text),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("secondary_status", sa.Text),
    sa.Column("expiration_date", sa.Date),
    _text_array("classifications"),
    sa.Column("list_date", sa.Date, nullable=False),
)

# --- leads ---------------------------------------------------------------------------------------

# One row per permit evaluated by match. A permit keeps its row as it moves from Waiting or Hold
# to Lead. Duplicates merged by enrich list their permit numbers on the surviving lead.
# contractor_name and contractor_phone are copied from contractors so a sent list never changes.
leads = sa.Table(
    "leads",
    metadata,
    sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
    sa.Column("permit_number", sa.Text, nullable=False, unique=True),
    _text_array("merged_permit_numbers"),
    sa.Column("week", sa.Date, nullable=False),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("reason", sa.Text),
    sa.Column("license_number", sa.Text),
    sa.Column("value", sa.Numeric(14, 2)),
    sa.Column("issued_date", sa.Date),  # copied by enrich; lists may not read permits
    sa.Column("category", sa.Text),
    sa.Column("summary", sa.Text),
    sa.Column("label_source", sa.Text),
    sa.Column("address", sa.Text),
    sa.Column("zipcode", sa.Text),
    sa.Column("neighborhood", sa.Text),
    sa.Column("contractor_name", sa.Text),
    sa.Column("contractor_phone", sa.Text),
    sa.Column("activity", sa.Integer),
    sa.Column("contractor_type", sa.Text),
    _recorded_at("created_at"),
    _recorded_at("updated_at"),
    _one_of("status", LEAD_STATUSES),
    _one_of("label_source", LABEL_SOURCES, nullable=True),
    sa.Index(None, "week", "status"),
)

label_examples = sa.Table(
    "label_examples",
    metadata,
    sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
    sa.Column("description", sa.Text, nullable=False),
    sa.Column("category", sa.Text, nullable=False),
    sa.Column("summary", sa.Text),
    _recorded_at("created_at"),
)

# --- customers -----------------------------------------------------------------------------------

# status is set from stripe_status by status_rules, except Paused, which only you set.
customers = sa.Table(
    "customers",
    metadata,
    sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
    _text_array("emails"),
    sa.Column("stripe_id", sa.Text, unique=True),
    sa.Column("stripe_status", sa.Text),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("plan", sa.Text),
    sa.Column("monthly_amount", sa.Numeric(10, 2)),
    _text_array("zip_codes"),
    _text_array("categories"),
    sa.Column("minimum_value", sa.Numeric(14, 2)),
    sa.Column("contractor_type", sa.Text),
    _text_array("excluded_licenses"),
    _recorded_at("created_at"),
    _recorded_at("updated_at"),
    _one_of("status", CUSTOMER_STATUSES),
)

# --- lists ---------------------------------------------------------------------------------------

lists = sa.Table(
    "lists",
    metadata,
    sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
    sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), nullable=False),
    sa.Column("week", sa.Date, nullable=False),
    sa.Column("status", sa.Text, nullable=False, server_default="Draft"),
    _text_array("flags"),
    sa.Column("approved_at", sa.DateTime(timezone=True)),
    sa.Column("sent_at", sa.DateTime(timezone=True)),
    _recorded_at("created_at"),
    sa.UniqueConstraint("customer_id", "week"),
    _one_of("status", LIST_STATUSES),
)

list_items = sa.Table(
    "list_items",
    metadata,
    sa.Column(
        "list_id", sa.Integer, sa.ForeignKey("lists.id", ondelete="CASCADE"), primary_key=True
    ),
    sa.Column("lead_id", sa.BigInteger, sa.ForeignKey("leads.id"), primary_key=True),
    sa.Column("position", sa.Integer, nullable=False),
)

# --- feedback ------------------------------------------------------------------------------------

# customer_id is null for a reply that matched no customer (it goes to Needs attention).
replies = sa.Table(
    "replies",
    metadata,
    sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
    sa.Column("gmail_message_id", sa.Text, nullable=False, unique=True),
    sa.Column("from_address", sa.Text, nullable=False),
    sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id")),
    sa.Column("list_id", sa.Integer, sa.ForeignKey("lists.id")),
    sa.Column("subject", sa.Text),
    sa.Column("text", sa.Text, nullable=False),
    sa.Column("tag", sa.Text),
    sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    _one_of("tag", REPLY_TAGS, nullable=True),
)

# --- monitoring ----------------------------------------------------------------------------------

runs = sa.Table(
    "runs",
    metadata,
    sa.Column("id", sa.Integer, sa.Identity(), primary_key=True),
    sa.Column("program", sa.Text, nullable=False),
    sa.Column("week", sa.Date),
    _recorded_at("started_at"),
    sa.Column("finished_at", sa.DateTime(timezone=True)),
    sa.Column("status", sa.Text, nullable=False, server_default="Running"),
    sa.Column("row_counts", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    sa.Column("error", sa.Text),
    _text_array("flags"),  # why a run finished Flagged
    _one_of("status", RUN_STATUSES),
    sa.Index(None, "program", "started_at"),
)

# --- dashboard -----------------------------------------------------------------------------------

# One row per dashboard sign-in (ADR-030). The cookie holds the session id; only a keyed hash of it
# is stored, and nothing about who signed in, since only the owner can.
sessions = sa.Table(
    "sessions",
    metadata,
    sa.Column("id_hash", sa.Text, primary_key=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("revoked_at", sa.DateTime(timezone=True)),
)

# --- core ----------------------------------------------------------------------------------------

settings = sa.Table(
    "settings",
    metadata,
    sa.Column("name", sa.Text, primary_key=True),
    sa.Column("value", JSONB, nullable=False),
    _recorded_at("updated_at"),
)
