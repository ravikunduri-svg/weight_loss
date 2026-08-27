CREATE TABLE IF NOT EXISTS users (
    telegram_id        BIGINT PRIMARY KEY,
    name               TEXT NOT NULL,
    age                INT NOT NULL,
    gender             TEXT NOT NULL,
    height_cm          INT NOT NULL,
    weight_kg          NUMERIC(5,1) NOT NULL,
    target_weight_kg   NUMERIC(5,1) NOT NULL,
    health_conditions  TEXT[] DEFAULT '{}',
    food_pref          TEXT NOT NULL,
    activity_level     TEXT NOT NULL,
    goal_months        INT NOT NULL,
    timezone           TEXT DEFAULT 'Asia/Kolkata',
    onboarded_at       TIMESTAMPTZ,
    active             BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS plans (
    id                 SERIAL PRIMARY KEY,
    telegram_id        BIGINT REFERENCES users(telegram_id),
    week_number        INT NOT NULL,
    start_date         DATE NOT NULL,
    daily_calories     INT NOT NULL,
    macro_split        JSONB NOT NULL,
    meal_framework     JSONB NOT NULL,
    workout_plan       JSONB NOT NULL,
    groq_notes         TEXT,
    created_at         TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS daily_logs (
    id                 SERIAL PRIMARY KEY,
    telegram_id        BIGINT REFERENCES users(telegram_id),
    log_date           DATE NOT NULL,
    meal_status        TEXT,
    workout_done       BOOLEAN,
    free_text          TEXT,
    groq_analysis      TEXT,
    weight_kg          NUMERIC(5,1),
    logged_at          TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(telegram_id, log_date)
);

CREATE TABLE IF NOT EXISTS indian_foods (
    id                 SERIAL PRIMARY KEY,
    name               TEXT NOT NULL,
    category           TEXT NOT NULL,
    calories_per_100g  INT NOT NULL,
    protein_g          NUMERIC(4,1),
    carbs_g            NUMERIC(4,1),
    fat_g              NUMERIC(4,1),
    veg                BOOLEAN DEFAULT TRUE,
    tags               TEXT[] DEFAULT '{}'
);
