# pip install customtkinter plyer

import customtkinter as ctk
import sqlite3
import datetime
import time
import threading
from plyer import notification

class DatabaseManager:
    def __init__(self, db_path='productivity_game.db'):
        self.db_path = db_path
        self.init_db()

    def init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_stats (
                id INTEGER PRIMARY KEY,
                level INTEGER DEFAULT 1,
                xp INTEGER DEFAULT 0,
                current_streak INTEGER DEFAULT 0,
                total_streaks INTEGER DEFAULT 0,
                last_login DATE DEFAULT NULL
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS quests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                rank TEXT NOT NULL,
                xp_value INTEGER NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at DATE DEFAULT CURRENT_DATE
            )
        ''')
        # Insert default user_stats if not exists
        cursor.execute('INSERT OR IGNORE INTO user_stats (id) VALUES (1)')
        conn.commit()
        conn.close()

    def get_user_stats(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT level, xp, current_streak, total_streaks, last_login FROM user_stats WHERE id=1')
        row = cursor.fetchone()
        conn.close()
        return row

    def update_user_stats(self, level, xp, current_streak, total_streaks, last_login):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE user_stats SET level=?, xp=?, current_streak=?, total_streaks=?, last_login=? WHERE id=1
        ''', (level, xp, current_streak, total_streaks, last_login))
        conn.commit()
        conn.close()

    def get_quests(self, date=None):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        if date:
            cursor.execute('SELECT id, title, rank, xp_value, status, created_at FROM quests WHERE created_at=?', (date,))
        else:
            cursor.execute('SELECT id, title, rank, xp_value, status, created_at FROM quests ORDER BY created_at DESC')
        rows = cursor.fetchall()
        conn.close()
        return rows

    def add_quest(self, title, rank, xp_value):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('INSERT INTO quests (title, rank, xp_value) VALUES (?, ?, ?)', (title, rank, xp_value))
        conn.commit()
        conn.close()

    def update_quest_status(self, quest_id, status):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('UPDATE quests SET status=? WHERE id=?', (status, quest_id))
        conn.commit()
        conn.close()

    def mark_pending_as_failed(self, date):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("UPDATE quests SET status='failed' WHERE status='pending' AND created_at=?", (date,))
        conn.commit()
        conn.close()

class QuestLogic:
    def __init__(self, db_manager):
        self.db = db_manager
        self.rank_xp = {'E': 10, 'D': 20, 'C': 30, 'B': 50, 'A': 70, 'S': 100}

    def calculate_xp_needed(self, level):
        return int(100 * (1.2 ** (level - 1)))

    def add_xp(self, xp_gain):
        level, xp, current_streak, total_streaks, last_login = self.db.get_user_stats()
        xp += xp_gain
        xp_needed = self.calculate_xp_needed(level)
        while xp >= xp_needed:
            xp -= xp_needed
            level += 1
            xp_needed = self.calculate_xp_needed(level)
        self.db.update_user_stats(level, xp, current_streak, total_streaks, last_login)

    def complete_quest(self, quest_id):
        quests = self.db.get_quests()
        for q in quests:
            if q[0] == quest_id and q[4] == 'pending':
                self.db.update_quest_status(quest_id, 'completed')
                self.add_xp(q[3])
                break

    def check_daily_reset(self):
        today = datetime.date.today()
        level, xp, current_streak, total_streaks, last_login = self.db.get_user_stats()
        if last_login and datetime.date.fromisoformat(last_login) < today:
            # Mark pending as failed
            yesterday = (today - datetime.timedelta(days=1)).isoformat()
            self.db.mark_pending_as_failed(yesterday)
            # Check if all quests were completed yesterday
            yesterday_quests = self.db.get_quests(yesterday)
            all_completed = all(q[4] == 'completed' for q in yesterday_quests)
            if all_completed and yesterday_quests:
                current_streak += 1
                total_streaks = max(total_streaks, current_streak)
            else:
                current_streak = 0
            self.db.update_user_stats(level, xp, current_streak, total_streaks, today.isoformat())
        elif not last_login:
            self.db.update_user_stats(level, xp, current_streak, total_streaks, today.isoformat())

    def get_time_to_reset(self):
        now = datetime.datetime.now()
        reset_time = now.replace(hour=23, minute=59, second=59, microsecond=0)
        if now >= reset_time:
            reset_time += datetime.timedelta(days=1)
        return (reset_time - now).total_seconds()

    def notify_if_pending(self):
        pending = [q for q in self.db.get_quests(datetime.date.today().isoformat()) if q[4] == 'pending']
        if pending:
            notification.notify(
                title='Productivity Game',
                message='You have pending quests! Complete them before the day ends.',
                timeout=10
            )

class AppInterface(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Productivity Game - Solo Leveling Style")
        self.geometry("800x600")
        self.resizable(True, True)

        self.db = DatabaseManager()
        self.logic = QuestLogic(self.db)
        self.logic.check_daily_reset()

        # Grid configuration for responsiveness
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Tabview
        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.tabview.add("Dashboard")
        self.tabview.add("Quests")
        self.tabview.add("History")

        # Dashboard
        self.setup_dashboard()

        # Quests
        self.setup_quests()

        # History
        self.setup_history()

        # Timer
        self.timer_label = ctk.CTkLabel(self, text="Time to reset: --:--:--")
        self.timer_label.grid(row=1, column=0, pady=5)
        self.update_timer()

        # Notification thread
        threading.Thread(target=self.check_notification, daemon=True).start()

    def setup_dashboard(self):
        frame = self.tabview.tab("Dashboard")
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        level, xp, current_streak, total_streaks, _ = self.logic.db.get_user_stats()
        xp_needed = self.logic.calculate_xp_needed(level)

        self.level_label = ctk.CTkLabel(frame, text=f"Level: {level}", font=ctk.CTkFont(size=20))
        self.level_label.pack(pady=10)

        self.xp_progress = ctk.CTkProgressBar(frame, width=400)
        self.xp_progress.set(xp / xp_needed)
        self.xp_progress.pack(pady=10)

        self.xp_label = ctk.CTkLabel(frame, text=f"XP: {xp}/{xp_needed}")
        self.xp_label.pack(pady=5)

        self.streak_label = ctk.CTkLabel(frame, text=f"Current Streak: {current_streak} days")
        self.streak_label.pack(pady=10)

    def setup_quests(self):
        frame = self.tabview.tab("Quests")
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        # Add quest form
        self.title_entry = ctk.CTkEntry(frame, placeholder_text="Quest Title")
        self.title_entry.pack(pady=5)

        self.rank_var = ctk.StringVar(value="E")
        self.rank_menu = ctk.CTkOptionMenu(frame, values=["E", "D", "C", "B", "A", "S"], variable=self.rank_var)
        self.rank_menu.pack(pady=5)

        self.add_button = ctk.CTkButton(frame, text="Add Quest", command=self.add_quest)
        self.add_button.pack(pady=5)

        # Quest list
        self.quest_frame = ctk.CTkScrollableFrame(frame)
        self.quest_frame.pack(fill="both", expand=True, pady=10)
        self.update_quest_list()

    def add_quest(self):
        title = self.title_entry.get()
        rank = self.rank_var.get()
        if title:
            xp_value = self.logic.rank_xp[rank]
            self.logic.db.add_quest(title, rank, xp_value)
            self.title_entry.delete(0, 'end')
            self.update_quest_list()
            self.update_dashboard()

    def update_quest_list(self):
        for widget in self.quest_frame.winfo_children():
            widget.destroy()
        quests = self.logic.db.get_quests(datetime.date.today().isoformat())
        for q in quests:
            if q[4] == 'pending':
                quest_label = ctk.CTkLabel(self.quest_frame, text=f"{q[1]} (Rank {q[2]}) - {q[3]} XP")
                quest_label.pack(pady=2)
                complete_button = ctk.CTkButton(self.quest_frame, text="Complete", command=lambda id=q[0]: self.complete_quest(id))
                complete_button.pack(pady=2)

    def complete_quest(self, quest_id):
        self.logic.complete_quest(quest_id)
        self.update_quest_list()
        self.update_dashboard()
        self.update_history()

    def setup_history(self):
        frame = self.tabview.tab("History")
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        self.history_frame = ctk.CTkScrollableFrame(frame)
        self.history_frame.pack(fill="both", expand=True, pady=10)
        self.update_history()

    def update_history(self):
        for widget in self.history_frame.winfo_children():
            widget.destroy()
        quests = self.logic.db.get_quests()
        for q in quests:
            status = q[4]
            if status in ['completed', 'failed']:
                color = "green" if status == 'completed' else "red"
                quest_label = ctk.CTkLabel(self.history_frame, text=f"{q[5]}: {q[1]} (Rank {q[2]}) - {status.upper()}", text_color=color)
                quest_label.pack(pady=2)

    def update_dashboard(self):
        level, xp, current_streak, total_streaks, _ = self.logic.db.get_user_stats()
        xp_needed = self.logic.calculate_xp_needed(level)
        self.level_label.configure(text=f"Level: {level}")
        self.xp_progress.set(xp / xp_needed)
        self.xp_label.configure(text=f"XP: {xp}/{xp_needed}")
        self.streak_label.configure(text=f"Current Streak: {current_streak} days")

    def update_timer(self):
        seconds = self.logic.get_time_to_reset()
        hours, remainder = divmod(int(seconds), 3600)
        minutes, seconds = divmod(remainder, 60)
        self.timer_label.configure(text=f"Time to reset: {hours:02d}:{minutes:02d}:{seconds:02d}")
        self.after(1000, self.update_timer)

    def check_notification(self):
        while True:
            seconds = self.logic.get_time_to_reset()
            if 7200 <= seconds <= 7300:  # Around 2 hours
                self.logic.notify_if_pending()
            time.sleep(60)  # Check every minute

if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")
    app = AppInterface()
    app.mainloop()