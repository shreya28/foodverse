"""FoodVerse relational schema (PostgreSQL).

Derived values (amount spent, remaining budget, Last Call stock left, match scores shown on
cards) are calculated from these records at read time and never stored.
"""

import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

Money = Numeric(10, 2)


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _tags() -> Mapped[list[str]]:
    return mapped_column(ARRAY(String(40)), nullable=False, server_default="{}", default=list)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


# ---------------------------------------------------------------- people


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _uuid()
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # "student" or "admin". Admins are created only with `python -m app.cli create-admin`.
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="student", server_default="student")

    profile: Mapped["StudentProfile"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    preference: Mapped["FoodPreference"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="ck_users_email_lower"),
        CheckConstraint("role IN ('student','admin')", name="ck_users_role"),
    )


class StudentProfile(TimestampMixin, Base):
    __tablename__ = "student_profiles"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    campus: Mapped[str] = mapped_column(String(120), nullable=False, default="SRMIST Kattankulathur")
    hostel: Mapped[str | None] = mapped_column(String(80))
    department: Mapped[str | None] = mapped_column(String(80))
    year_of_study: Mapped[int | None] = mapped_column(SmallInteger)
    user: Mapped[User] = relationship(back_populates="profile")
    __table_args__ = (CheckConstraint("year_of_study IS NULL OR year_of_study BETWEEN 1 AND 6", name="ck_profile_year"),)


class FoodPreference(TimestampMixin, Base):
    """Food DNA: the persistent preference profile used by every module."""

    __tablename__ = "food_preferences"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    cuisines: Mapped[list[str]] = _tags()
    categories: Mapped[list[str]] = _tags()
    diet_type: Mapped[str] = mapped_column(String(20), nullable=False, default="any")
    allergies: Mapped[list[str]] = _tags()
    dislikes: Mapped[list[str]] = _tags()
    spice_level: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=3)
    budget_min: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    budget_max: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    meal_slots: Mapped[list[str]] = _tags()
    nutrition_priority: Mapped[str] = mapped_column(String(20), nullable=False, default="balanced")
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    user: Mapped[User] = relationship(back_populates="preference")
    __table_args__ = (
        CheckConstraint("spice_level BETWEEN 1 AND 5", name="ck_pref_spice"),
        CheckConstraint("budget_min >= 0 AND budget_max >= budget_min", name="ck_pref_budget"),
        CheckConstraint("diet_type IN ('any','vegetarian','eggetarian','vegan','jain')", name="ck_pref_diet"),
        CheckConstraint("nutrition_priority IN ('light','balanced','high_protein','indulgent')", name="ck_pref_nutrition"),
    )


# ---------------------------------------------------------------- catalogue


class Restaurant(TimestampMixin, Base):
    __tablename__ = "restaurants"
    id: Mapped[uuid.UUID] = _uuid()
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    area: Mapped[str] = mapped_column(String(120), nullable=False)
    cuisines: Mapped[list[str]] = _tags()
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    demo_rating: Mapped[float | None] = mapped_column(Float)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    schedules: Mapped[list["RestaurantSchedule"]] = relationship(back_populates="restaurant", cascade="all, delete-orphan")
    items: Mapped[list["FoodItem"]] = relationship(back_populates="restaurant")
    __table_args__ = (CheckConstraint("demo_rating IS NULL OR demo_rating BETWEEN 0 AND 5", name="ck_restaurant_rating"),)


class RestaurantSchedule(Base):
    """Opening window for one weekday. close_time earlier than open_time means it closes after midnight."""

    __tablename__ = "restaurant_schedules"
    id: Mapped[uuid.UUID] = _uuid()
    restaurant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False)
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0 = Monday
    open_time: Mapped[time] = mapped_column(Time, nullable=False)
    close_time: Mapped[time] = mapped_column(Time, nullable=False)
    restaurant: Mapped[Restaurant] = relationship(back_populates="schedules")
    __table_args__ = (
        CheckConstraint("day_of_week BETWEEN 0 AND 6", name="ck_schedule_dow"),
        UniqueConstraint("restaurant_id", "day_of_week", "open_time", name="uq_schedule_window"),
        Index("ix_schedule_restaurant_dow", "restaurant_id", "day_of_week"),
    )


class FoodItem(TimestampMixin, Base):
    __tablename__ = "food_items"
    id: Mapped[uuid.UUID] = _uuid()
    restaurant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False)
    slug: Mapped[str] = mapped_column(String(140), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    cuisine: Mapped[str] = mapped_column(String(40), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    diet: Mapped[str] = mapped_column(String(20), nullable=False)  # veg | egg | non_veg
    diet_tags: Mapped[list[str]] = _tags()  # vegan, jain, gluten_free ...
    flavour_tags: Mapped[list[str]] = _tags()  # spicy, tangy, cheesy ...
    spice_level: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=2)
    prep_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=20)
    meal_slots: Mapped[list[str]] = _tags()  # breakfast, lunch, evening, late_night
    demo_rating: Mapped[float | None] = mapped_column(Float)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    restaurant: Mapped[Restaurant] = relationship(back_populates="items")
    nutrition: Mapped["NutritionInformation"] = relationship(back_populates="food_item", uselist=False, cascade="all, delete-orphan")
    __table_args__ = (
        CheckConstraint("price > 0", name="ck_item_price"),
        CheckConstraint("diet IN ('veg','egg','non_veg')", name="ck_item_diet"),
        CheckConstraint("spice_level BETWEEN 1 AND 5", name="ck_item_spice"),
        Index("ix_items_restaurant", "restaurant_id"),
        Index("ix_items_cuisine_price", "cuisine", "price"),
        Index("ix_items_category", "category"),
    )


class NutritionInformation(TimestampMixin, Base):
    __tablename__ = "nutrition_information"
    id: Mapped[uuid.UUID] = _uuid()
    food_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food_items.id", ondelete="CASCADE"), unique=True, nullable=False)
    serving: Mapped[str] = mapped_column(String(60), nullable=False, default="1 serving")
    calories: Mapped[int] = mapped_column(Integer, nullable=False)
    protein_g: Mapped[float] = mapped_column(Float, nullable=False)
    carbs_g: Mapped[float] = mapped_column(Float, nullable=False)
    fat_g: Mapped[float] = mapped_column(Float, nullable=False)
    fibre_g: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    ingredients: Mapped[list[str]] = _tags()
    allergens: Mapped[list[str]] = _tags()
    # 'estimate' = typical values for the dish, not lab-verified. 'verified' requires a cited source.
    source_type: Mapped[str] = mapped_column(String(20), nullable=False, default="estimate")
    source_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    food_item: Mapped[FoodItem] = relationship(back_populates="nutrition")
    __table_args__ = (
        CheckConstraint("calories >= 0 AND protein_g >= 0 AND carbs_g >= 0 AND fat_g >= 0", name="ck_nutrition_positive"),
        CheckConstraint("source_type IN ('estimate','verified')", name="ck_nutrition_source"),
    )


class SavedFoodItem(Base):
    __tablename__ = "saved_food_items"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    food_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food_items.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    food_item: Mapped[FoodItem] = relationship()
    __table_args__ = (UniqueConstraint("user_id", "food_item_id", name="uq_saved_item"),)


# ---------------------------------------------------------------- Pocket


class Budget(TimestampMixin, Base):
    __tablename__ = "budgets"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    month: Mapped[date] = mapped_column(Date, nullable=False)  # first day of the month
    monthly_limit: Mapped[Decimal] = mapped_column(Money, nullable=False)
    weekly_limit: Mapped[Decimal | None] = mapped_column(Money)
    daily_target: Mapped[Decimal | None] = mapped_column(Money)
    alert_threshold_pct: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=80)
    __table_args__ = (
        UniqueConstraint("user_id", "month", name="uq_budget_month"),
        CheckConstraint("monthly_limit > 0", name="ck_budget_monthly"),
        CheckConstraint("weekly_limit IS NULL OR weekly_limit > 0", name="ck_budget_weekly"),
        CheckConstraint("daily_target IS NULL OR daily_target > 0", name="ck_budget_daily"),
        CheckConstraint("extract(day from month) = 1", name="ck_budget_month_start"),
        CheckConstraint("alert_threshold_pct BETWEEN 50 AND 100", name="ck_budget_alert"),
    )


class Expense(TimestampMixin, Base):
    __tablename__ = "expenses"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    note: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    spent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    food_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("food_items.id", ondelete="SET NULL"))
    # Id of the Last Call reservation or experience booking that created this expense, so a
    # cancellation can remove the matching spend. Null for manual entries.
    source_ref: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_expense_amount"),
        CheckConstraint(
            "category IN ('meals','snacks','beverages','late_night','groceries','dining_out','last_call','experiences')",
            name="ck_expense_category",
        ),
        CheckConstraint("source IN ('manual','crave_ai','discover','last_call','experience')", name="ck_expense_source"),
        Index("ix_expenses_user_spent", "user_id", "spent_at"),
    )


# ---------------------------------------------------------------- Crave AI


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    is_saved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    messages: Mapped[list["ConversationMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ConversationMessage.created_at"
    )
    __table_args__ = (Index("ix_conversations_user_updated", "user_id", "updated_at"),)


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    id: Mapped[uuid.UUID] = _uuid()
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(12), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[dict | None] = mapped_column(JSONB)
    meta: Mapped[dict | None] = mapped_column(JSONB)  # engine used, context snapshot, follow-ups
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    recommendations: Mapped[list["Recommendation"]] = relationship(order_by="Recommendation.rank")
    __table_args__ = (
        CheckConstraint("role IN ('user','assistant')", name="ck_message_role"),
        Index("ix_messages_conversation", "conversation_id", "created_at"),
    )


class Recommendation(Base):
    __tablename__ = "recommendations"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    food_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("food_items.id", ondelete="CASCADE"), nullable=False)
    message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("conversation_messages.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    rank: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    breakdown: Mapped[dict] = mapped_column(JSONB, nullable=False)
    reasons: Mapped[list[str]] = mapped_column(ARRAY(String(200)), nullable=False, server_default="{}", default=list)
    surplus_listing_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("surplus_listings.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    food_item: Mapped[FoodItem] = relationship()
    feedback: Mapped["RecommendationFeedback | None"] = relationship(back_populates="recommendation", uselist=False)
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 1", name="ck_rec_score"),
        CheckConstraint("source IN ('crave_ai','home','discover')", name="ck_rec_source"),
        Index("ix_recs_user_created", "user_id", "created_at"),
    )


class RecommendationFeedback(TimestampMixin, Base):
    __tablename__ = "recommendation_feedback"
    id: Mapped[uuid.UUID] = _uuid()
    recommendation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recommendations.id", ondelete="CASCADE"), unique=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    vote: Mapped[str] = mapped_column(String(10), nullable=False)
    comment: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    recommendation: Mapped[Recommendation] = relationship(back_populates="feedback")
    __table_args__ = (CheckConstraint("vote IN ('up','down','chosen')", name="ck_feedback_vote"),)


# ---------------------------------------------------------------- Last Call


class SurplusListing(TimestampMixin, Base):
    __tablename__ = "surplus_listings"
    id: Mapped[uuid.UUID] = _uuid()
    restaurant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False)
    food_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("food_items.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    original_price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    discounted_price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    quantity_total: Mapped[int] = mapped_column(Integer, nullable=False)
    collect_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    collect_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    best_before: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    diet: Mapped[str] = mapped_column(String(20), nullable=False, default="veg")
    diet_tags: Mapped[list[str]] = _tags()
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    restaurant: Mapped[Restaurant] = relationship()
    food_item: Mapped[FoodItem | None] = relationship()
    __table_args__ = (
        CheckConstraint("discounted_price > 0 AND discounted_price < original_price", name="ck_surplus_price"),
        CheckConstraint("quantity_total > 0", name="ck_surplus_qty"),
        CheckConstraint("collect_until > collect_from AND best_before >= collect_until", name="ck_surplus_window"),
        CheckConstraint("status IN ('active','paused','withdrawn')", name="ck_surplus_status"),
        Index("ix_surplus_status_until", "status", "collect_until"),
    )


class SurplusReservation(TimestampMixin, Base):
    __tablename__ = "surplus_reservations"
    id: Mapped[uuid.UUID] = _uuid()
    listing_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("surplus_listings.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    quantity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    pickup_code: Mapped[str] = mapped_column(String(12), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="reserved")
    listing: Mapped[SurplusListing] = relationship()
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 5", name="ck_reservation_qty"),
        CheckConstraint("status IN ('pending_payment','reserved','collected','cancelled')", name="ck_reservation_status"),
        Index("ix_reservations_listing_status", "listing_id", "status"),
        Index("ix_reservations_user", "user_id", "created_at"),
    )


# ---------------------------------------------------------------- Experiences


class Experience(TimestampMixin, Base):
    __tablename__ = "experiences"
    id: Mapped[uuid.UUID] = _uuid()
    slug: Mapped[str] = mapped_column(String(140), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    occasions: Mapped[list[str]] = _tags()
    cuisine: Mapped[str] = mapped_column(String(40), nullable=False)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    highlights: Mapped[list[str]] = mapped_column(ARRAY(String(160)), nullable=False, server_default="{}", default=list)
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    venue_name: Mapped[str] = mapped_column(String(140), nullable=False)
    area: Mapped[str] = mapped_column(String(120), nullable=False)
    price_per_person: Mapped[Decimal] = mapped_column(Money, nullable=False)
    min_group: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    max_group: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=10)
    duration_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    time_slots: Mapped[list[str]] = _tags()
    demo_rating: Mapped[float | None] = mapped_column(Float)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    __table_args__ = (
        CheckConstraint(
            "kind IN ('group_dining','birthday','food_trail','cuisine_discovery','outing')", name="ck_experience_kind"
        ),
        CheckConstraint("price_per_person > 0", name="ck_experience_price"),
        CheckConstraint("min_group >= 1 AND max_group >= min_group", name="ck_experience_group"),
    )


class ExperienceBooking(TimestampMixin, Base):
    __tablename__ = "experience_bookings"
    id: Mapped[uuid.UUID] = _uuid()
    experience_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("experiences.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    group_size: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    booking_date: Mapped[date] = mapped_column(Date, nullable=False)
    time_slot: Mapped[str] = mapped_column(String(20), nullable=False)
    occasion: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    price_per_person: Mapped[Decimal] = mapped_column(Money, nullable=False)
    reference: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="confirmed")
    experience: Mapped[Experience] = relationship()
    __table_args__ = (
        CheckConstraint("group_size BETWEEN 1 AND 30", name="ck_booking_group"),
        CheckConstraint("status IN ('pending_payment','confirmed','cancelled')", name="ck_booking_status"),
        Index("ix_bookings_user", "user_id", "booking_date"),
    )


class AiUsage(Base):
    """Crave AI messages answered by an LLM per day, for the site ("all") and per hashed visitor."""

    __tablename__ = "ai_usage"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Payment(TimestampMixin, Base):
    """A Razorpay (test mode) order for an experience booking or a Last Call reservation."""

    __tablename__ = "payments"
    id: Mapped[uuid.UUID] = _uuid()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    purpose: Mapped[str] = mapped_column(String(30), nullable=False)
    ref_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    log_expense: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    razorpay_order_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="created")
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_payment_amount"),
        CheckConstraint("purpose IN ('experience_booking','last_call_reservation')", name="ck_payment_purpose"),
        CheckConstraint("status IN ('created','paid','cancelled')", name="ck_payment_status"),
    )


from app.models.platform import AdminAuditLog, Event, LlmCall, PipelineRun  # noqa: E402,F401
from app.models.data import (  # noqa: E402,F401
    ApprovalRequest, DataQualityResult, FeatureStat, IngestedRecord, ItemDemandHourly, ItemFeatures, Notification,
    QuarantinedRecord, RecommendationDaily, SchemaObservation, UserFeatures, UserItemInteraction, UserSpendDaily,
)

from app.models.ml import ModelVersion  # noqa: E402,F401
from app.models.agents import AgentAction, AgentStep, AgentTask  # noqa: E402,F401
from app.models.munchi import MunchiConversation, MunchiMessage, MunchiSetting  # noqa: E402,F401
from app.models.rag import KnowledgeChunk, KnowledgeDocument, RagEvalRun, RagQueryLog  # noqa: E402,F401
from app.events.capture import install as _install_capture  # noqa: E402

_install_capture()
