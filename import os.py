import os
import re
import sqlite3
import bcrypt
from datetime import datetime, date, timedelta

import flet as ft


APP_TITLE = "Personalized Exercise & BMI Tracker"
DB_FILE = "exercise_records.db"

QUOTES = [
    "Every step counts. Keep moving!",
    "You are stronger than you think.",
    "Great things never come from comfort zones.",
    "Your only limit is your mind.",
    "Push yourself, because no one else is going to do it for you.",
    "It always seems impossible until it's done.",
]

CALORIE_TABLE = {
    "Running": {"Light": 8, "Moderate": 10, "Vigorous": 14},
    "Walking": {"Light": 2.5, "Moderate": 3.5, "Vigorous": 5},
    "Cycling": {"Light": 4, "Moderate": 7, "Vigorous": 11},
    "Swimming": {"Light": 5, "Moderate": 8, "Vigorous": 11},
    "Yoga": {"Light": 3, "Moderate": 4, "Vigorous": 5},
    "Strength Training": {"Light": 4, "Moderate": 6, "Vigorous": 8},
    "Rowing": {"Light": 4, "Moderate": 7, "Vigorous": 11},
    "HIIT": {"Light": 6, "Moderate": 10, "Vigorous": 15},
    "Pilates": {"Light": 3, "Moderate": 4, "Vigorous": 5},
    "Dancing": {"Light": 4, "Moderate": 6, "Vigorous": 9},
    "Boxing": {"Light": 6, "Moderate": 9, "Vigorous": 13},
    "Football": {"Light": 5, "Moderate": 7, "Vigorous": 10},
    "Basketball": {"Light": 5, "Moderate": 7, "Vigorous": 10},
    "Badminton": {"Light": 4, "Moderate": 5, "Vigorous": 7},
    "Tennis": {"Light": 5, "Moderate": 7, "Vigorous": 9},
    "Volleyball": {"Light": 3, "Moderate": 4, "Vigorous": 6},
    "Jump Rope": {"Light": 8, "Moderate": 10, "Vigorous": 14},
    "Other": {"Light": 3, "Moderate": 5, "Vigorous": 7},
}

THEMES = {
    "Light": {
        "bg": "#F4F7FB", "surface": "#FFFFFF", "text": "#17243A",
        "muted": "#68758A", "primary": "#2864DC", "secondary": "#E8F0FF",
        "success": "#079B72", "danger": "#D94343", "border": "#DCE4EF",
    },
    "Dark": {
        "bg": "#111827", "surface": "#1F2937", "text": "#F3F4F6",
        "muted": "#AAB4C3", "primary": "#82AFFF", "secondary": "#293B59",
        "success": "#20C997", "danger": "#F07178", "border": "#374151",
    },
    "Pink": {
        "bg": "#FFF3F6", "surface": "#FFFFFF", "text": "#42212D",
        "muted": "#876B76", "primary": "#D72660", "secondary": "#FCE1EA",
        "success": "#079B72", "danger": "#D94343", "border": "#F0CCD8",
    },
}


def bmi_category(bmi):
    if bmi is None:
        return "Not available"
    if bmi < 18.5:
        return "Underweight"
    if bmi < 25:
        return "Normal"
    if bmi < 30:
        return "Overweight"
    if bmi < 35:
        return "Obese (Class I)"
    if bmi < 40:
        return "Obese (Class II)"
    return "Obese (Class III)"


class ExerciseTracker:
    def __init__(self, page: ft.Page):
        self.page = page
        self.color_mode = "Light"
        self.current_user_id = None
        self.current_username = None
        self.user_profile = {"weight": None, "height": None}
        self.editing_exercise_id = None
        script_db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_FILE)
        legacy_db_path = os.path.abspath(DB_FILE)
        # The previous version used a relative path (the VS Code terminal folder).
        # Reuse that database when it exists so registered accounts and workouts remain available.
        if os.path.exists(script_db_path):
            self.db_path = script_db_path
        elif os.path.exists(legacy_db_path):
            self.db_path = legacy_db_path
        else:
            self.db_path = script_db_path
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.setup_database()
        self.setup_page()
        self.build_shared_controls()
        self.show_login_view()

    @property
    def colors(self):
        return THEMES[self.color_mode]

    def setup_page(self):
        self.page.title = APP_TITLE
        self.page.window_width = 1180
        self.page.window_height = 900
        self.page.padding = 18
        self.page.bgcolor = self.colors["bg"]
        self.page.theme_mode = "dark" if self.color_mode == "Dark" else "light"
        self.page.horizontal_alignment = "center"
        self.page.scroll = "auto"

    def setup_database(self):
        cur = self.conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password BLOB NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS exercises (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                exercise_type TEXT NOT NULL,
                duration INTEGER NOT NULL,
                notes TEXT,
                bmi REAL,
                weight REAL,
                height REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        # Safe migrations: keep existing user accounts and workout history.
        for table, column, definition in [
            ("users", "weight", "REAL"),
            ("users", "height", "REAL"),
            ("exercises", "intensity", "TEXT"),
            ("exercises", "calories", "REAL"),
        ]:
            existing = {
                row["name"] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()
            }
            if column not in existing:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_exercises_user_date ON exercises(user_id, date)")
        self.conn.commit()

    def build_shared_controls(self):
        self.theme_dropdown = ft.Dropdown(
            label="Theme",
            width=125,
            value=self.color_mode,
            options=[ft.dropdown.Option(x) for x in THEMES],
            on_change=self.change_theme,
        )
        self.loading = ft.ProgressRing(visible=False, width=22, height=22)
        self.login_username = ft.TextField(label="Username", prefix_icon="person", width=330)
        self.login_password = ft.TextField(
            label="Password", prefix_icon="lock", password=True, can_reveal_password=True, width=330
        )
        self.reg_username = ft.TextField(label="Username", prefix_icon="person", width=330)
        self.reg_password = ft.TextField(
            label="Password", prefix_icon="lock", password=True, can_reveal_password=True, width=330
        )
        self.reg_confirm = ft.TextField(
            label="Confirm password", prefix_icon="lock", password=True,
            can_reveal_password=True, width=330
        )
        self.reg_weight = ft.TextField(label="Weight (kg)", width=155, keyboard_type="number")
        self.reg_height = ft.TextField(label="Height (cm)", width=155, keyboard_type="number")

    def change_theme(self, e):
        selected = self.theme_dropdown.value or "Light"
        self.color_mode = selected if selected in THEMES else "Light"
        self.page.bgcolor = self.colors["bg"]
        self.page.theme_mode = "dark" if self.color_mode == "Dark" else "light"
        if self.current_user_id:
            self.show_main_view()
        elif getattr(self, "register_mode", False):
            self.show_register_view()
        else:
            self.show_login_view()

    def text(self, value, size=14, color=None, weight=None, **kwargs):
        return ft.Text(
            str(value), size=size, color=color or self.colors["text"],
            weight=weight, **kwargs
        )

    def card(self, controls, width=None, padding=18):
        return ft.Container(
            content=ft.Column(controls, spacing=10),
            bgcolor=self.colors["surface"],
            border=ft.border.all(1, self.colors["border"]),
            border_radius=16,
            padding=padding,
            width=width,
        )

    def section_title(self, title, subtitle=None):
        items = [self.text(title, 19, self.colors["text"], "bold")]
        if subtitle:
            items.append(self.text(subtitle, 12, self.colors["muted"]))
        return ft.Column(items, spacing=3)

    def show_message(self, message, title="Notice"):
        dlg = ft.AlertDialog(
            modal=True,
            title=self.text(title, 19, self.colors["primary"], "bold"),
            content=self.text(message, 14),
            actions=[ft.TextButton("OK", on_click=lambda e: self.close_dialog(dlg))],
        )
        self.page.open(dlg)

    def close_dialog(self, dlg):
        self.page.close(dlg)

    def validate_username(self, username):
        if not 4 <= len(username) <= 20:
            return False, "Username must contain 4 to 20 characters."
        if not re.fullmatch(r"[A-Za-z0-9_]+", username):
            return False, "Use only letters, numbers, and underscores in your username."
        return True, ""

    def validate_number(self, raw, label, optional=False):
        raw = (raw or "").strip()
        if not raw and optional:
            return None
        try:
            number = float(raw)
        except ValueError:
            raise ValueError(f"{label} must be a valid number.")
        if number <= 0:
            raise ValueError(f"{label} must be greater than zero.")
        return number

    def show_login_view(self):
        self.register_mode = False
        self.login_username.value = ""
        self.login_password.value = ""
        self.theme_dropdown.value = self.color_mode
        self.page.clean()
        content = self.card([
            ft.Row([
                ft.Icon("fitness_center", size=34, color=self.colors["primary"]),
                ft.Column([
                    self.text("Welcome back", 25, self.colors["primary"], "bold"),
                    self.text("Sign in to continue your fitness journey.", 12, self.colors["muted"]),
                ], spacing=2, expand=True),
            ]),
            self.login_username,
            self.login_password,
            ft.ElevatedButton(
                "Login", icon="login", on_click=self.login,
                width=330, height=46, bgcolor=self.colors["primary"],
                color="#FFFFFF",
            ),
            ft.Row([
                self.text("New here?", 13, self.colors["muted"]),
                ft.TextButton("Create an account", on_click=lambda e: self.show_register_view()),
            ], alignment="center"),
            ft.Row([self.theme_dropdown, self.loading], alignment="center"),
        ], width=390, padding=26)
        self.page.add(
            ft.Container(
                content=ft.Column([
                    self.text("PERSONALIZED EXERCISE & BMI TRACKER", 12, self.colors["muted"], "bold"),
                    content,
                    self.text("Your progress starts with one step.", 12, self.colors["muted"]),
                ], horizontal_alignment="center", spacing=18),
                alignment=ft.alignment.center,
                expand=True,
            )
        )
        self.page.update()

    def show_register_view(self):
        self.register_mode = True
        for field in (self.reg_username, self.reg_password, self.reg_confirm, self.reg_weight, self.reg_height):
            field.value = ""
        self.theme_dropdown.value = self.color_mode
        self.page.clean()
        content = self.card([
            self.text("Create your account", 25, self.colors["primary"], "bold"),
            self.text("Your details are stored locally on this computer.", 12, self.colors["muted"]),
            self.reg_username,
            self.reg_password,
            self.reg_confirm,
            ft.Row([self.reg_weight, self.reg_height], alignment="center"),
            ft.ElevatedButton(
                "Register", icon="person_add", on_click=self.register,
                width=330, height=46, bgcolor=self.colors["primary"], color="#FFFFFF",
            ),
            ft.TextButton("Back to login", icon="arrow_back", on_click=lambda e: self.show_login_view()),
            ft.Row([self.theme_dropdown, self.loading], alignment="center"),
        ], width=390, padding=26)
        self.page.add(ft.Container(content=content, alignment=ft.alignment.center, expand=True))
        self.page.update()

    def login(self, e):
        username = (self.login_username.value or "").strip()
        password = self.login_password.value or ""
        try:
            valid, error = self.validate_username(username)
            if not valid:
                raise ValueError(error)
            if not password:
                raise ValueError("Please enter your password.")
            row = self.conn.execute(
                "SELECT id, username, password, weight, height FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            if row is None:
                raise ValueError("Account not found. Please register this username first.")
            stored = row["password"]
            if isinstance(stored, str):
                stored = stored.encode("utf-8")
            try:
                password_ok = bcrypt.checkpw(password.encode("utf-8"), stored)
            except (ValueError, TypeError):
                raise ValueError("The saved password hash is invalid. Please contact the app administrator.")
            if not password_ok:
                raise ValueError("Incorrect username or password.")
            self.current_user_id = row["id"]
            self.current_username = row["username"]
            self.user_profile = {"weight": row["weight"], "height": row["height"]}
            self.show_main_view()
        except ValueError as ex:
            self.show_message(str(ex), "Login failed")
        except Exception as ex:
            print("Login error:", repr(ex))
            self.show_message(f"Could not log in: {ex}", "Login error")

    def register(self, e):
        username = (self.reg_username.value or "").strip()
        password = self.reg_password.value or ""
        confirm = self.reg_confirm.value or ""
        try:
            valid, error = self.validate_username(username)
            if not valid:
                raise ValueError(error)
            if len(password) < 6:
                raise ValueError("Password must contain at least 6 characters.")
            if password != confirm:
                raise ValueError("The passwords do not match.")
            weight = self.validate_number(self.reg_weight.value, "Weight", optional=True)
            height = self.validate_number(self.reg_height.value, "Height", optional=True)
            hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
            self.conn.execute(
                "INSERT INTO users (username, password, weight, height) VALUES (?, ?, ?, ?)",
                (username, hashed, weight, height),
            )
            self.conn.commit()
            self.show_login_view()
            self.login_username.value = username
            self.page.update()
            self.show_message("Registration successful. You can now log in.", "Account created")
        except sqlite3.IntegrityError:
            self.show_message("That username is already registered. Please choose another.", "Registration failed")
        except ValueError as ex:
            self.show_message(str(ex), "Check your details")
        except Exception as ex:
            self.conn.rollback()
            print("Registration error:", repr(ex))
            self.show_message(f"Registration failed: {ex}", "Error")

    def update_profile(self, e):
        try:
            weight = self.validate_number(self.profile_weight.value, "Weight", optional=True)
            height = self.validate_number(self.profile_height.value, "Height", optional=True)
            self.conn.execute(
                "UPDATE users SET weight=?, height=? WHERE id=?",
                (weight, height, self.current_user_id),
            )
            self.conn.commit()
            self.user_profile = {"weight": weight, "height": height}
            self.show_message("Your profile has been updated.", "Saved")
            self.refresh_dashboard()
        except ValueError as ex:
            self.show_message(str(ex), "Invalid profile")
        except Exception as ex:
            self.show_message(f"Could not update profile: {ex}", "Error")

    def calculate_bmi_value(self, weight, height_cm):
        if not weight or not height_cm:
            return None
        return round(float(weight) / ((float(height_cm) / 100) ** 2), 1)

    def estimate_calories(self, exercise_type, intensity, duration, weight):
        rate = CALORIE_TABLE.get(exercise_type, {}).get(intensity, 5)
        return round(rate * (float(weight or 70) / 70) * int(duration), 1)

    def calculate_bmi_click(self, e):
        try:
            weight = self.validate_number(self.entry_weight.value, "Weight", optional=True)
            height = self.validate_number(self.entry_height.value, "Height", optional=True)
            if weight is None:
                weight = self.user_profile.get("weight")
            if height is None:
                height = self.user_profile.get("height")
            bmi = self.calculate_bmi_value(weight, height)
            if bmi is None:
                self.bmi_result.value = "Add your weight and height to calculate BMI."
            else:
                self.bmi_result.value = f"BMI: {bmi} — {bmi_category(bmi)}"
            self.page.update()
        except ValueError as ex:
            self.show_message(str(ex), "Invalid measurement")

    def save_exercise(self, e):
        try:
            exercise_type = self.exercise_type.value
            intensity = self.exercise_intensity.value or "Moderate"
            if not exercise_type:
                raise ValueError("Please select an exercise type.")
            if not self.exercise_duration.value:
                raise ValueError("Please select the workout duration.")
            duration = int(self.exercise_duration.value)
            if duration < 1 or duration > 1440:
                raise ValueError("Duration must be between 1 and 1440 minutes.")
            weight = self.validate_number(self.entry_weight.value, "Weight", optional=True)
            height = self.validate_number(self.entry_height.value, "Height", optional=True)
            if weight is None:
                weight = self.user_profile.get("weight")
            if height is None:
                height = self.user_profile.get("height")
            bmi = self.calculate_bmi_value(weight, height)
            calories = self.estimate_calories(exercise_type, intensity, duration, weight)
            notes = (self.exercise_notes.value or "").strip()
            today = date.today().isoformat()

            if self.editing_exercise_id is None:
                self.conn.execute("""
                    INSERT INTO exercises
                    (user_id, date, exercise_type, intensity, duration, calories, notes, bmi, weight, height)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (self.current_user_id, today, exercise_type, intensity, duration,
                      calories, notes, bmi, weight, height))
                message = "Workout added successfully."
            else:
                self.conn.execute("""
                    UPDATE exercises
                    SET date=?, exercise_type=?, intensity=?, duration=?, calories=?,
                        notes=?, bmi=?, weight=?, height=?
                    WHERE id=? AND user_id=?
                """, (today, exercise_type, intensity, duration, calories, notes,
                      bmi, weight, height, self.editing_exercise_id, self.current_user_id))
                message = "Workout updated successfully."
            self.conn.commit()
            self.reset_exercise_form()
            self.refresh_dashboard()
            self.show_message(message, "Saved")
        except ValueError as ex:
            self.show_message(str(ex), "Check workout details")
        except Exception as ex:
            self.conn.rollback()
            print("Save exercise error:", repr(ex))
            self.show_message(f"Could not save workout: {ex}", "Error")

    def reset_exercise_form(self):
        self.editing_exercise_id = None
        self.exercise_type.value = None
        self.exercise_intensity.value = "Moderate"
        self.exercise_duration.value = None
        self.entry_weight.value = ""
        self.entry_height.value = ""
        self.exercise_notes.value = ""
        self.bmi_result.value = ""
        self.save_button.text = "Add workout"
        self.save_button.icon = "add"

    def edit_exercise(self, exercise_id):
        row = self.conn.execute(
            "SELECT * FROM exercises WHERE id=? AND user_id=?",
            (exercise_id, self.current_user_id),
        ).fetchone()
        if not row:
            self.show_message("That workout could not be found.", "Not found")
            return
        self.editing_exercise_id = exercise_id
        self.exercise_type.value = row["exercise_type"]
        self.exercise_intensity.value = row["intensity"] or "Moderate"
        self.exercise_duration.value = str(row["duration"])
        self.entry_weight.value = str(row["weight"] or "")
        self.entry_height.value = str(row["height"] or "")
        self.exercise_notes.value = row["notes"] or ""
        self.bmi_result.value = ""
        self.save_button.text = "Update workout"
        self.save_button.icon = "save"
        self.page.update()

    def delete_exercise(self, exercise_id):
        def confirm_delete(e):
            self.page.close(dialog)
            try:
                self.conn.execute(
                    "DELETE FROM exercises WHERE id=? AND user_id=?",
                    (exercise_id, self.current_user_id),
                )
                self.conn.commit()
                self.refresh_dashboard()
            except Exception as ex:
                self.show_message(f"Could not delete workout: {ex}", "Error")

        dialog = ft.AlertDialog(
            modal=True,
            title=self.text("Delete workout?", 18, self.colors["danger"], "bold"),
            content=self.text("This workout record will be permanently deleted."),
            actions=[
                ft.TextButton("Cancel", on_click=lambda e: self.page.close(dialog)),
                ft.TextButton("Delete", on_click=confirm_delete),
            ],
        )
        self.page.open(dialog)

    def get_workout_data(self):
        return self.conn.execute("""
            SELECT id, date, exercise_type, intensity, duration, calories, notes, bmi, weight, height
            FROM exercises WHERE user_id=?
            ORDER BY date DESC, id DESC
        """, (self.current_user_id,)).fetchall()

    def calculate_streak(self, rows):
        workout_dates = sorted(
            {date.fromisoformat(r["date"]) for r in rows if r["date"]},
            reverse=True,
        )
        if not workout_dates:
            return 0
        today = date.today()
        if workout_dates[0] not in (today, today - timedelta(days=1)):
            return 0
        streak = 1
        previous = workout_dates[0]
        for day in workout_dates[1:]:
            if (previous - day).days == 1:
                streak += 1
                previous = day
            else:
                break
        return streak

    def metric_card(self, icon, label, value, note):
        return ft.Container(
            content=ft.Row([
                ft.Container(
                    content=ft.Icon(icon, color=self.colors["primary"], size=25),
                    bgcolor=self.colors["secondary"], padding=12, border_radius=12,
                ),
                ft.Column([
                    self.text(label, 12, self.colors["muted"]),
                    self.text(value, 23, self.colors["text"], "bold"),
                    self.text(note, 10, self.colors["muted"]),
                ], spacing=2, expand=True),
            ]),
            bgcolor=self.colors["surface"],
            border=ft.border.all(1, self.colors["border"]),
            border_radius=15,
            padding=14,
            width=225,
        )

    def build_exercise_form(self):
        self.exercise_type = ft.Dropdown(
            label="Exercise type", width=280,
            options=[ft.dropdown.Option(x) for x in CALORIE_TABLE],
        )
        self.exercise_intensity = ft.Dropdown(
            label="Intensity", width=165, value="Moderate",
            options=[ft.dropdown.Option(x) for x in ("Light", "Moderate", "Vigorous")],
        )
        self.exercise_duration = ft.Dropdown(
            label="Duration", width=165,
            options=[ft.dropdown.Option(str(x)) for x in range(5, 181, 5)],
        )
        self.entry_weight = ft.TextField(label="Weight (kg)", width=155, keyboard_type="number")
        self.entry_height = ft.TextField(label="Height (cm)", width=155, keyboard_type="number")
        self.exercise_notes = ft.TextField(
            label="Notes (optional)", multiline=True, min_lines=2, max_lines=3,
            expand=True,
        )
        self.bmi_result = self.text("", 13, self.colors["primary"], "bold")
        self.save_button = ft.ElevatedButton(
            "Add workout", icon="add", on_click=self.save_exercise,
            bgcolor=self.colors["success"], color="#FFFFFF",
        )

    def refresh_dashboard(self):
        if not self.current_user_id:
            return
        self.show_main_view()

    def show_main_view(self):
        self.page.clean()
        self.theme_dropdown.value = self.color_mode
        self.profile_weight = ft.TextField(
            label="Weight (kg)", width=155, keyboard_type="number",
            value=str(self.user_profile.get("weight") or ""),
        )
        self.profile_height = ft.TextField(
            label="Height (cm)", width=155, keyboard_type="number",
            value=str(self.user_profile.get("height") or ""),
        )
        self.build_exercise_form()
        rows = self.get_workout_data()
        total_minutes = sum((r["duration"] or 0) for r in rows)
        total_calories = sum((r["calories"] or 0) for r in rows)
        streak = self.calculate_streak(rows)
        latest_bmi = next((r["bmi"] for r in rows if r["bmi"]), None)
        if latest_bmi is None:
            latest_bmi = self.calculate_bmi_value(
                self.user_profile.get("weight"), self.user_profile.get("height")
            )
        bmi_display = f"{latest_bmi:.1f}" if latest_bmi is not None else "—"

        header_actions = []
        if self.current_username == "admin":
            header_actions.append(
                ft.OutlinedButton("Manage users", icon="group", on_click=self.show_manage_users)
            )
        header_actions.extend([
            self.theme_dropdown,
            ft.OutlinedButton("Logout", icon="logout", on_click=lambda e: self.logout()),
        ])
        header = ft.Row([
            ft.Row([
                ft.Container(
                    content=ft.Icon("fitness_center", color="#FFFFFF", size=24),
                    bgcolor=self.colors["primary"], padding=12, border_radius=12,
                ),
                ft.Column([
                    self.text("Fitness dashboard", 23, self.colors["text"], "bold"),
                    self.text(f"Welcome back, {self.current_username}!", 12, self.colors["muted"]),
                ], spacing=2),
            ]),
            ft.Row(header_actions, alignment="end", wrap=True),
        ], alignment="space_between", vertical_alignment="center", wrap=True)

        metrics = ft.Row([
            self.metric_card("timer", "TOTAL WORKOUT TIME", f"{total_minutes} min", "Across all your workouts"),
            self.metric_card("local_fire_department", "CALORIES BURNED", f"{total_calories:.0f} kcal", "Estimated total"),
            self.metric_card("monitor_weight", "LATEST BMI", bmi_display, bmi_category(latest_bmi)),
            self.metric_card("emoji_events", "CURRENT STREAK", f"{streak} days", "Consecutive workout days"),
        ], wrap=True, spacing=12, run_spacing=12)

        profile_card = self.card([
            self.section_title("Your profile", "Update your measurements for BMI and calorie estimates."),
            ft.Row([
                self.profile_weight, self.profile_height,
                ft.ElevatedButton(
                    "Save profile", icon="save", on_click=self.update_profile,
                    bgcolor=self.colors["primary"], color="#FFFFFF", height=48,
                ),
            ], wrap=True, vertical_alignment="center"),
        ])

        self.card_form = self.card([
            self.section_title("Log a workout", "Record an activity to build your progress history."),
            ft.Row([self.exercise_type, self.exercise_intensity], wrap=True),
            ft.Row([self.exercise_duration, self.entry_weight, self.entry_height], wrap=True),
            self.bmi_result,
            ft.ElevatedButton(
                "Calculate BMI", icon="calculate", on_click=self.calculate_bmi_click,
                bgcolor=self.colors["secondary"], color=self.colors["primary"],
            ),
            self.exercise_notes,
            ft.Row([
                self.save_button,
                ft.TextButton("Clear", icon="refresh", on_click=lambda e: self.reset_exercise_form()),
            ]),
        ])

        activity_controls = []
        if not rows:
            activity_controls.append(
                ft.Container(
                    content=ft.Column([
                        ft.Icon("directions_run", size=38, color=self.colors["muted"]),
                        self.text("No workouts yet", 16, self.colors["text"], "bold"),
                        self.text("Your saved exercise sessions will appear here.", 12, self.colors["muted"]),
                    ], horizontal_alignment="center", spacing=6),
                    padding=24, alignment=ft.alignment.center,
                )
            )
        else:
            for r in rows[:30]:
                try:
                    display_date = date.fromisoformat(r["date"]).strftime("%b %d, %Y")
                except Exception:
                    display_date = r["date"] or ""
                subtitle = f'{r["intensity"] or "Moderate"} • {r["duration"]} min • {float(r["calories"] or 0):.0f} kcal'
                if r["notes"]:
                    subtitle += f' • {r["notes"]}'
                activity_controls.append(
                    ft.Container(
                        content=ft.Row([
                            ft.Container(
                                content=ft.Icon("fitness_center", color=self.colors["primary"]),
                                bgcolor=self.colors["secondary"], padding=10, border_radius=10,
                            ),
                            ft.Column([
                                self.text(f'{r["exercise_type"]}  ·  {display_date}', 14, self.colors["text"], "bold"),
                                self.text(subtitle, 11, self.colors["muted"]),
                            ], spacing=3, expand=True),
                            ft.IconButton(
                                icon="edit", tooltip="Edit workout",
                                on_click=lambda e, workout_id=r["id"]: self.edit_exercise(workout_id),
                            ),
                            ft.IconButton(
                                icon="delete_outline", tooltip="Delete workout",
                                icon_color=self.colors["danger"],
                                on_click=lambda e, workout_id=r["id"]: self.delete_exercise(workout_id),
                            ),
                        ], vertical_alignment="center"),
                        padding=10,
                        border=ft.border.only(bottom=ft.BorderSide(1, self.colors["border"])),
                    )
                )
        activity_card = self.card([
            self.section_title("Recent activity", "Your latest 30 saved workouts."),
            ft.Column(activity_controls, spacing=2),
        ])

        progress_card = self.card([
            self.section_title("Your progress", "Small consistent actions build long-term results."),
            ft.Row([
                ft.Icon("local_fire_department", color="#F5A623", size=25),
                self.text(f"{streak}-day activity streak", 16, self.colors["text"], "bold"),
            ]),
            self.text(
                f"You have recorded {len(rows)} workout session(s), {total_minutes} total minutes, "
                f"and approximately {total_calories:.0f} kcal burned.",
                13, self.colors["muted"],
            ),
            self.text("“Keep showing up. Every workout counts.”", 13, self.colors["primary"]),
        ])

        main_column = ft.Column([
            header,
            ft.Divider(color=self.colors["border"]),
            metrics,
            profile_card,
            self.card_form,
            activity_card,
            progress_card,
            self.text("BMI and calorie values are estimates and are not medical diagnoses.", 10, self.colors["muted"]),
        ], spacing=16, expand=True)
        self.page.add(ft.Container(content=main_column, width=1050, padding=10))
        self.page.update()

    def logout(self):
        self.current_user_id = None
        self.current_username = None
        self.user_profile = {"weight": None, "height": None}
        self.editing_exercise_id = None
        self.show_login_view()

    def show_manage_users(self, e=None):
        if self.current_username != "admin":
            self.show_message("Only the admin account can manage users.", "Access denied")
            return
        rows = self.conn.execute(
            "SELECT id, username, weight, height, created_at FROM users ORDER BY id"
        ).fetchall()
        user_controls = []
        for user in rows:
            if user["id"] == self.current_user_id:
                continue
            user_controls.append(ft.ListTile(
                leading=ft.Icon("person_outline"),
                title=self.text(user["username"], 14, self.colors["text"], "bold"),
                subtitle=self.text(
                    f'Weight: {user["weight"] or "—"} kg · Height: {user["height"] or "—"} cm',
                    11, self.colors["muted"],
                ),
                trailing=ft.IconButton(
                    icon="delete_outline", icon_color=self.colors["danger"],
                    on_click=lambda e, uid=user["id"]: self.admin_delete_user(uid),
                ),
            ))
        self.page.clean()
        self.page.add(self.card([
            self.text("Manage users", 23, self.colors["primary"], "bold"),
            ft.Column(user_controls or [self.text("No other users.", 13)], spacing=4),
            ft.TextButton("Back to dashboard", icon="arrow_back", on_click=lambda e: self.show_main_view()),
        ], width=700))
        self.page.update()

    def admin_delete_user(self, user_id):
        def do_delete(e):
            self.page.close(dialog)
            self.conn.execute("DELETE FROM exercises WHERE user_id=?", (user_id,))
            self.conn.execute("DELETE FROM users WHERE id=?", (user_id,))
            self.conn.commit()
            self.show_manage_users()

        dialog = ft.AlertDialog(
            modal=True,
            title=self.text("Delete this user?", 18, self.colors["danger"], "bold"),
            content=self.text("This also deletes that user's exercise history."),
            actions=[
                ft.TextButton("Cancel", on_click=lambda e: self.page.close(dialog)),
                ft.TextButton("Delete", on_click=do_delete),
            ],
        )
        self.page.open(dialog)

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass


def main(page: ft.Page):
    app = ExerciseTracker(page)
    page.on_disconnect = lambda e: app.close()


if __name__ == "__main__":
    ft.app(target=main)
