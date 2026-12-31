# -*- coding: utf-8 -*-
"""学生管理系统后端（Flask + MySQL）

角色：admin（管理员）/ teacher（教师）/ student（学生）
功能：注册登录、修改密码、仪表盘统计、用户管理、班级管理、学生管理、
      课程管理、成绩管理、成绩统计、公告管理、考勤管理、请假审批、
      学生自助服务、CSV 导出、操作日志。
"""

"sdasd"
"sadasdsadasd"
"测试提交1"
"测试提交2"
"测试提交3"
"测试提交4"
"测试提交5"
"测试提交6"

"sssssss"
"sssssss"
"sssssss"
"sssssss"
"sssssss"
import csv
import io
import os
import re
from datetime import date, datetime
from functools import wraps

from flask import Flask, Response, jsonify, request, session
import pymysql
from pymysql.cursors import DictCursor
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__, static_folder="static", static_url_path="")

# 会话签名密钥：生产环境务必通过环境变量 SECRET_KEY 设置。
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-key-change-me")

# 数据库连接配置：默认使用本地开发配置，可通过环境变量覆盖。
DB_CONFIG = {
    "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "user": os.getenv("MYSQL_USER", "root"),
    "password": os.getenv("MYSQL_PASSWORD", "123456"),
    "database": os.getenv("MYSQL_DATABASE", "student_db"),
    "charset": "utf8mb4",
    "cursorclass": DictCursor,
}

VALID_GENDERS = {"male", "female", "other"}
VALID_ROLES = {"admin", "teacher", "student"}
VALID_ATT_STATUS = {"present", "late", "leave", "absent"}
VALID_LEAVE_STATUS = {"pending", "approved", "rejected"}
DEFAULT_ADMIN = {"username": "admin", "password": "admin123", "real_name": "系统管理员"}


def get_conn():
    """创建数据库连接。"""
    return pymysql.connect(**DB_CONFIG)


def init_db():
    """初始化数据库和表（幂等，可重复执行），并内置默认管理员。"""
    admin_conn = pymysql.connect(
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        charset="utf8mb4",
    )
    try:
        with admin_conn.cursor() as cur:
            cur.execute(
                "CREATE DATABASE IF NOT EXISTS `%s` "
                "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                % DB_CONFIG["database"]
            )
        admin_conn.commit()
    finally:
        admin_conn.close()

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(50) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    real_name VARCHAR(50) NOT NULL,
                    role ENUM('admin','teacher','student') NOT NULL DEFAULT 'teacher',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS classes (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(50) NOT NULL,
                    head_teacher_id INT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT fk_class_teacher FOREIGN KEY (head_teacher_id)
                        REFERENCES users(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS students (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(50) NOT NULL,
                    gender ENUM('male','female','other') NOT NULL DEFAULT 'other',
                    age INT NOT NULL DEFAULT 0,
                    class_id INT NULL,
                    phone VARCHAR(20) DEFAULT '',
                    email VARCHAR(100) DEFAULT '',
                    user_id INT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uk_student_user (user_id),
                    CONSTRAINT fk_student_class FOREIGN KEY (class_id)
                        REFERENCES classes(id) ON DELETE SET NULL,
                    CONSTRAINT fk_student_user FOREIGN KEY (user_id)
                        REFERENCES users(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS courses (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(50) NOT NULL,
                    teacher_id INT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT fk_course_teacher FOREIGN KEY (teacher_id)
                        REFERENCES users(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS scores (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    student_id INT NOT NULL,
                    course_id INT NOT NULL,
                    score DECIMAL(5,1) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uk_student_course (student_id, course_id),
                    CONSTRAINT fk_score_student FOREIGN KEY (student_id)
                        REFERENCES students(id) ON DELETE CASCADE,
                    CONSTRAINT fk_score_course FOREIGN KEY (course_id)
                        REFERENCES courses(id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS announcements (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    title VARCHAR(100) NOT NULL,
                    content TEXT NOT NULL,
                    author_id INT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT fk_announcement_author FOREIGN KEY (author_id)
                        REFERENCES users(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS attendance (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    student_id INT NOT NULL,
                    att_date DATE NOT NULL,
                    status ENUM('present','late','leave','absent') NOT NULL DEFAULT 'present',
                    remark VARCHAR(100) DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uk_attendance (student_id, att_date),
                    CONSTRAINT fk_att_student FOREIGN KEY (student_id)
                        REFERENCES students(id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            # 请假申请：学生提交，班主任/管理员审批。
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS leave_requests (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    student_id INT NOT NULL,
                    reason VARCHAR(200) NOT NULL,
                    start_date DATE NOT NULL,
                    end_date DATE NOT NULL,
                    status ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
                    reviewer_id INT NULL,
                    review_note VARCHAR(200) DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TIMESTAMP NULL,
                    CONSTRAINT fk_leave_student FOREIGN KEY (student_id)
                        REFERENCES students(id) ON DELETE CASCADE,
                    CONSTRAINT fk_leave_reviewer FOREIGN KEY (reviewer_id)
                        REFERENCES users(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )
            # 操作日志：记录关键操作，供管理员审计。
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NULL,
                    action VARCHAR(50) NOT NULL,
                    detail VARCHAR(255) DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT fk_audit_user FOREIGN KEY (user_id)
                        REFERENCES users(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """
            )

            # ---- 兼容旧版本数据库：扩展角色枚举、给 students 补 user_id 列 ----
            try:
                cur.execute(
                    "ALTER TABLE users MODIFY role "
                    "ENUM('admin','teacher','student') NOT NULL DEFAULT 'teacher'"
                )
            except pymysql.MySQLError:
                pass

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'students' "
                "AND COLUMN_NAME = 'user_id'",
                (DB_CONFIG["database"],),
            )
            if cur.fetchone()["cnt"] == 0:
                cur.execute("ALTER TABLE students ADD COLUMN user_id INT NULL")
                cur.execute(
                    "ALTER TABLE students ADD UNIQUE KEY uk_student_user (user_id)"
                )
                try:
                    cur.execute(
                        "ALTER TABLE students ADD CONSTRAINT fk_student_user "
                        "FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL"
                    )
                except pymysql.MySQLError:
                    pass

            # 内置默认管理员（仅当 users 表为空时）。
            cur.execute("SELECT COUNT(*) AS cnt FROM users")
            if cur.fetchone()["cnt"] == 0:
                cur.execute(
                    "INSERT INTO users (username, password_hash, real_name, role) "
                    "VALUES (%s, %s, %s, 'admin')",
                    (
                        DEFAULT_ADMIN["username"],
                        generate_password_hash(DEFAULT_ADMIN["password"]),
                        DEFAULT_ADMIN["real_name"],
                    ),
                )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- 工具函数

@app.route("/")
def index():
    return app.send_static_file("index.html")


def error_response(message, status=400):
    return jsonify({"ok": False, "message": message}), status


def json_rows(rows, date_fields=()):
    """把 date/datetime 对象转成字符串，避免 JSON 序列化问题。"""
    for row in rows:
        for f in date_fields:
            if row.get(f) is not None:
                row[f] = str(row[f])
    return rows


def current_user():
    """返回当前登录用户的 id 和 role（未登录返回 None）。"""
    uid = session.get("user_id")
    role = session.get("role")
    if uid is None or role is None:
        return None
    return {"id": uid, "role": role}


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            return error_response("请先登录", 401)
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None:
                return error_response("请先登录", 401)
            if user["role"] not in roles:
                return error_response("没有权限执行此操作", 403)
            return f(*args, **kwargs)
        return wrapper
    return deco


def log_action(conn, user_id, action, detail=""):
    """在已有连接内记录一条操作日志（失败不影响主流程）。"""
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_logs (user_id, action, detail) VALUES (%s, %s, %s)",
                (user_id, action, detail[:255]),
            )
    except pymysql.MySQLError:
        pass


def get_teacher_class_ids(conn, user_id):
    """返回某教师担任班主任的班级 id 列表。"""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id FROM classes WHERE head_teacher_id = %s", (user_id,)
        )
        return [row["id"] for row in cur.fetchall()]


def teacher_owns_course(conn, user_id, course_id):
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id FROM courses WHERE id = %s AND teacher_id = %s",
            (course_id, user_id),
        )
        return cur.fetchone() is not None


def teacher_owns_student(conn, user_id, student_id):
    """返回 True（拥有）/ False（不拥有）/ None（学生不存在）。"""
    with conn.cursor() as cur:
        cur.execute("SELECT class_id FROM students WHERE id = %s", (student_id,))
        row = cur.fetchone()
    if row is None:
        return None
    if row["class_id"] is None:
        return False
    return row["class_id"] in get_teacher_class_ids(conn, user_id)


def validate_class(data):
    if data is None:
        return None, "请求体必须是 JSON"
    name = str(data.get("name", "")).strip()
    if not name:
        return None, "班级名称不能为空"
    if len(name) > 50:
        return None, "班级名称不能超过 50 个字符"
    head_teacher_id = data.get("head_teacher_id")
    if head_teacher_id in ("", None, "null"):
        head_teacher_id = None
    else:
        try:
            head_teacher_id = int(head_teacher_id)
        except (TypeError, ValueError):
            return None, "班主任选择不正确"
    return {"name": name, "head_teacher_id": head_teacher_id}, None


def validate_course(data):
    if data is None:
        return None, "请求体必须是 JSON"
    name = str(data.get("name", "")).strip()
    if not name:
        return None, "课程名称不能为空"
    if len(name) > 50:
        return None, "课程名称不能超过 50 个字符"
    teacher_id = data.get("teacher_id")
    if teacher_id in ("", None, "null"):
        teacher_id = None
    else:
        try:
            teacher_id = int(teacher_id)
        except (TypeError, ValueError):
            return None, "授课教师选择不正确"
    return {"name": name, "teacher_id": teacher_id}, None


def validate_student(data, partial=False):
    if data is None:
        return None, "请求体必须是 JSON"

    cleaned = {}

    if not partial or "name" in data:
        name = str(data.get("name", "")).strip()
        if not name:
            return None, "姓名不能为空"
        if len(name) > 50:
            return None, "姓名长度不能超过 50 个字符"
        cleaned["name"] = name

    if not partial or "gender" in data:
        gender = str(data.get("gender", "other")).strip().lower()
        if gender not in VALID_GENDERS:
            return None, "性别必须是 male/female/other 之一"
        cleaned["gender"] = gender

    if not partial or "age" in data:
        try:
            age = int(data.get("age"))
        except (TypeError, ValueError):
            return None, "年龄必须是整数"
        if age < 1 or age > 150:
            return None, "年龄必须在 1 到 150 之间"
        cleaned["age"] = age

    if not partial or "class_id" in data:
        class_id = data.get("class_id")
        if class_id in ("", None, "null"):
            cleaned["class_id"] = None
        else:
            try:
                cleaned["class_id"] = int(class_id)
            except (TypeError, ValueError):
                return None, "班级选择不正确"

    if "phone" in data:
        phone = str(data.get("phone", "")).strip()
        if len(phone) > 20:
            return None, "电话长度不能超过 20 个字符"
        cleaned["phone"] = phone

    if "email" in data:
        email = str(data.get("email", "")).strip()
        if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            return None, "邮箱格式不正确"
        if len(email) > 100:
            return None, "邮箱长度不能超过 100 个字符"
        cleaned["email"] = email

    return cleaned, None


def validate_user(data, partial=False):
    if data is None:
        return None, "请求体必须是 JSON"

    cleaned = {}

    if not partial or "username" in data:
        username = str(data.get("username", "")).strip()
        if not username:
            return None, "用户名不能为空"
        if len(username) > 50 or not re.match(r"^[A-Za-z0-9_]+$", username):
            return None, "用户名只能包含字母、数字、下划线，且不超过 50 个字符"
        cleaned["username"] = username

    if not partial or "real_name" in data:
        real_name = str(data.get("real_name", "")).strip()
        if not real_name:
            return None, "姓名不能为空"
        if len(real_name) > 50:
            return None, "姓名不能超过 50 个字符"
        cleaned["real_name"] = real_name

    if "password" in data and data.get("password"):
        password = str(data["password"])
        if len(password) < 6:
            return None, "密码长度不能少于 6 位"
        cleaned["password_hash"] = generate_password_hash(password)

    if "role" in data:
        role = str(data.get("role", "teacher")).strip().lower()
        if role not in VALID_ROLES:
            return None, "角色必须是 admin/teacher/student 之一"
        cleaned["role"] = role

    return cleaned, None


def validate_score(data):
    if data is None:
        return None, "请求体必须是 JSON"
    try:
        student_id = int(data.get("student_id"))
        course_id = int(data.get("course_id"))
        score = float(data.get("score"))
    except (TypeError, ValueError):
        return None, "学生、课程或成绩格式不正确"
    if score < 0 or score > 100:
        return None, "成绩必须在 0 到 100 之间"
    return {
        "student_id": student_id,
        "course_id": course_id,
        "score": round(score, 1),
    }, None


def validate_announcement(data):
    if data is None:
        return None, "请求体必须是 JSON"
    title = str(data.get("title", "")).strip()
    content = str(data.get("content", "")).strip()
    if not title:
        return None, "公告标题不能为空"
    if len(title) > 100:
        return None, "公告标题不能超过 100 个字符"
    if not content:
        return None, "公告内容不能为空"
    return {"title": title, "content": content}, None


def validate_leave(data):
    if data is None:
        return None, "请求体必须是 JSON"
    reason = str(data.get("reason", "")).strip()
    if not reason:
        return None, "请假事由不能为空"
    if len(reason) > 200:
        return None, "请假事由不能超过 200 个字符"
    start_date = str(data.get("start_date", "")).strip()
    end_date = str(data.get("end_date", "")).strip()
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError:
        return None, "日期格式不正确，应为 YYYY-MM-DD"
    if end < start:
        return None, "结束日期不能早于开始日期"
    return {
        "reason": reason,
        "start_date": start_date,
        "end_date": end_date,
    }, None


def get_student_id_by_user(conn, user_id):
    """根据登录用户 id 查询对应学生档案 id，无则返回 None。"""
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM students WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
    return row["id"] if row else None


def csv_response(filename, headers, rows):
    """生成带 BOM 的 CSV 下载响应（兼容 Excel 打开中文）。"""
    sio = io.StringIO()
    writer = csv.writer(sio)
    writer.writerow(headers)
    writer.writerows(rows)
    data = "\ufeff" + sio.getvalue()
    return Response(
        data.encode("utf-8"),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------------------------------------------------------------- 认证

@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True)
    cleaned, err = validate_user(data)
    if err:
        return error_response(err)
    role = cleaned.get("role", "teacher")
    if role not in ("teacher", "student"):
        return error_response("公开注册仅支持教师或学生角色")
    if "password_hash" not in cleaned:
        return error_response("密码不能为空")
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users (username, password_hash, real_name, role) "
                    "VALUES (%s, %s, %s, %s)",
                    (
                        cleaned["username"],
                        cleaned["password_hash"],
                        cleaned["real_name"],
                        role,
                    ),
                )
                user_id = cur.lastrowid
                if role == "student":
                    # 学生注册时同步创建一份学生档案，之后可自行完善信息。
                    cur.execute(
                        "INSERT INTO students "
                        "(name, gender, age, class_id, phone, email, user_id) "
                        "VALUES (%s, 'other', 0, NULL, '', '', %s)",
                        (cleaned["real_name"], user_id),
                    )
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True}), 201
    except pymysql.err.IntegrityError:
        return error_response("用户名已存在", 409)
    except pymysql.MySQLError as exc:
        return error_response(f"注册失败：{exc}", 500)


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        return error_response("用户名和密码不能为空")
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM users WHERE username = %s", (username,)
                )
                user = cur.fetchone()
        finally:
            conn.close()
        if user is None or not check_password_hash(user["password_hash"], password):
            return error_response("用户名或密码错误", 401)
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        return jsonify({
            "ok": True,
            "data": {
                "id": user["id"],
                "username": user["username"],
                "real_name": user["real_name"],
                "role": user["role"],
            },
        })
    except pymysql.MySQLError as exc:
        return error_response(f"登录失败：{exc}", 500)


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/auth/me", methods=["GET"])
def me():
    user = current_user()
    if user is None:
        return jsonify({"ok": True, "data": None})
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM users WHERE id = %s", (user["id"],))
                row = cur.fetchone()
        finally:
            conn.close()
        return jsonify({
            "ok": True,
            "data": {
                "id": row["id"],
                "username": row["username"],
                "real_name": row["real_name"],
                "role": row["role"],
            },
        })
    except pymysql.MySQLError as exc:
        return error_response(f"获取登录信息失败：{exc}", 500)


@app.route("/api/auth/password", methods=["PUT"])
@login_required
def change_password():
    data = request.get_json(silent=True) or {}
    old = str(data.get("old_password", ""))
    new = str(data.get("new_password", ""))
    if not old or not new:
        return error_response("旧密码和新密码不能为空")
    if len(new) < 6:
        return error_response("新密码长度不能少于 6 位")
    uid = current_user()["id"]
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT password_hash FROM users WHERE id = %s", (uid,)
                )
                row = cur.fetchone()
                if row is None or not check_password_hash(row["password_hash"], old):
                    return error_response("旧密码错误", 401)
                cur.execute(
                    "UPDATE users SET password_hash = %s WHERE id = %s",
                    (generate_password_hash(new), uid),
                )
                log_action(conn, uid, "修改密码", f"user={uid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"修改密码失败：{exc}", 500)


@app.route("/api/health", methods=["GET"])
def health():
    try:
        conn = get_conn()
        conn.close()
        return jsonify({"ok": True, "database": "connected"})
    except pymysql.MySQLError as exc:
        return error_response(f"数据库连接失败：{exc}", 500)


# ---------------------------------------------------------------- 仪表盘

@app.route("/api/dashboard", methods=["GET"])
@login_required
def dashboard():
    user = current_user()
    data = {}
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                if user["role"] == "admin":
                    cur.execute("SELECT COUNT(*) AS c FROM students")
                    data["student_count"] = cur.fetchone()["c"]
                    cur.execute("SELECT COUNT(*) AS c FROM classes")
                    data["class_count"] = cur.fetchone()["c"]
                    cur.execute("SELECT COUNT(*) AS c FROM courses")
                    data["course_count"] = cur.fetchone()["c"]
                    cur.execute(
                        "SELECT COUNT(*) AS c FROM users WHERE role = 'teacher'"
                    )
                    data["teacher_count"] = cur.fetchone()["c"]
                    cur.execute("SELECT COUNT(*) AS c FROM scores")
                    data["score_count"] = cur.fetchone()["c"]
                    cur.execute("SELECT COUNT(*) AS c FROM announcements")
                    data["announcement_count"] = cur.fetchone()["c"]
                    cur.execute(
                        "SELECT COUNT(*) AS c FROM attendance WHERE att_date = %s",
                        (date.today(),),
                    )
                    data["today_attendance_count"] = cur.fetchone()["c"]
                    cur.execute(
                        "SELECT COUNT(*) AS c FROM leave_requests WHERE status = 'pending'"
                    )
                    data["pending_leave_count"] = cur.fetchone()["c"]
                elif user["role"] == "teacher":
                    class_ids = get_teacher_class_ids(conn, user["id"])
                    data["class_count"] = len(class_ids)
                    if class_ids:
                        placeholders = ", ".join(["%s"] * len(class_ids))
                        cur.execute(
                            "SELECT COUNT(*) AS c FROM students "
                            "WHERE class_id IN ({})".format(placeholders),
                            class_ids,
                        )
                        data["student_count"] = cur.fetchone()["c"]
                    else:
                        data["student_count"] = 0
                    cur.execute(
                        "SELECT COUNT(*) AS c FROM courses WHERE teacher_id = %s",
                        (user["id"],),
                    )
                    data["course_count"] = cur.fetchone()["c"]
                    cur.execute(
                        "SELECT COUNT(*) AS c FROM scores sc "
                        "JOIN courses co ON sc.course_id = co.id "
                        "WHERE co.teacher_id = %s",
                        (user["id"],),
                    )
                    data["score_count"] = cur.fetchone()["c"]
                    cur.execute("SELECT COUNT(*) AS c FROM announcements")
                    data["announcement_count"] = cur.fetchone()["c"]
                    if class_ids:
                        placeholders = ", ".join(["%s"] * len(class_ids))
                        cur.execute(
                            "SELECT COUNT(*) AS c FROM leave_requests lr "
                            "JOIN students s ON lr.student_id = s.id "
                            "WHERE s.class_id IN ({}) AND lr.status = 'pending'".format(placeholders),
                            class_ids,
                        )
                        data["pending_leave_count"] = cur.fetchone()["c"]
                    else:
                        data["pending_leave_count"] = 0
                else:
                    student_id = get_student_id_by_user(conn, user["id"])
                    cur.execute("SELECT COUNT(*) AS c FROM announcements")
                    data["announcement_count"] = cur.fetchone()["c"]
                    if student_id:
                        cur.execute(
                            "SELECT COUNT(*) AS c, AVG(score) AS avg "
                            "FROM scores WHERE student_id = %s",
                            (student_id,),
                        )
                        row = cur.fetchone()
                        data["score_count"] = row["c"] or 0
                        data["avg_score"] = round(float(row["avg"]), 1) if row["avg"] is not None else 0
                        cur.execute(
                            "SELECT COUNT(*) AS c FROM attendance WHERE student_id = %s",
                            (student_id,),
                        )
                        data["attendance_count"] = cur.fetchone()["c"]
                        cur.execute(
                            "SELECT COUNT(*) AS c FROM leave_requests "
                            "WHERE student_id = %s AND status = 'pending'",
                            (student_id,),
                        )
                        data["pending_leave_count"] = cur.fetchone()["c"]
                    else:
                        data["score_count"] = 0
                        data["avg_score"] = 0
                        data["attendance_count"] = 0
                        data["pending_leave_count"] = 0
        finally:
            conn.close()
        return jsonify({"ok": True, "data": data})
    except pymysql.MySQLError as exc:
        return error_response(f"获取统计失败：{exc}", 500)


# ---------------------------------------------------------------- 用户管理（管理员）

@app.route("/api/users", methods=["GET"])
@role_required("admin")
def list_users():
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, username, real_name, role, created_at "
                    "FROM users ORDER BY id"
                )
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("created_at",))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询用户失败：{exc}", 500)


@app.route("/api/users", methods=["POST"])
@role_required("admin")
def create_user():
    data = request.get_json(silent=True)
    cleaned, err = validate_user(data)
    if err:
        return error_response(err)
    if "password_hash" not in cleaned:
        return error_response("密码不能为空")
    uid = current_user()["id"]
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users (username, password_hash, real_name, role) "
                    "VALUES (%s, %s, %s, %s)",
                    (
                        cleaned["username"],
                        cleaned["password_hash"],
                        cleaned["real_name"],
                        cleaned["role"],
                    ),
                )
                new_id = cur.lastrowid
                if cleaned["role"] == "student":
                    cur.execute(
                        "INSERT INTO students "
                        "(name, gender, age, class_id, phone, email, user_id) "
                        "VALUES (%s, 'other', 0, NULL, '', '', %s)",
                        (cleaned["real_name"], new_id),
                    )
                log_action(conn, uid, "新增用户", f"username={cleaned['username']} role={cleaned['role']}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True}), 201
    except pymysql.err.IntegrityError:
        return error_response("用户名已存在", 409)
    except pymysql.MySQLError as exc:
        return error_response(f"新增用户失败：{exc}", 500)


@app.route("/api/users/<int:uid>", methods=["PUT"])
@role_required("admin")
def update_user(uid):
    data = request.get_json(silent=True)
    cleaned, err = validate_user(data, partial=True)
    if err:
        return error_response(err)
    operator = current_user()["id"]
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT role FROM users WHERE id = %s", (uid,))
                target = cur.fetchone()
                if target is None:
                    return error_response("用户不存在", 404)
                # 防止误操作把最后一个管理员降级或修改自身角色。
                if "role" in cleaned and cleaned["role"] != "admin" and target["role"] == "admin":
                    cur.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'admin'")
                    if cur.fetchone()["c"] <= 1:
                        return error_response("系统至少保留一个管理员", 400)
                if uid == operator and "role" in cleaned and cleaned["role"] != "admin":
                    return error_response("不能修改自己的管理员角色", 400)
                fields = []
                args = []
                for key in ("username", "real_name", "role"):
                    if key in cleaned:
                        fields.append(f"{key} = %s")
                        args.append(cleaned[key])
                if "password_hash" in cleaned:
                    fields.append("password_hash = %s")
                    args.append(cleaned["password_hash"])
                if not fields:
                    return error_response("没有需要更新的字段")
                args.append(uid)
                cur.execute(f"UPDATE users SET {', '.join(fields)} WHERE id = %s", args)
                log_action(conn, operator, "修改用户", f"user={uid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.err.IntegrityError:
        return error_response("用户名已存在", 409)
    except pymysql.MySQLError as exc:
        return error_response(f"更新用户失败：{exc}", 500)


@app.route("/api/users/<int:uid>", methods=["DELETE"])
@role_required("admin")
def delete_user(uid):
    operator = current_user()["id"]
    if uid == operator:
        return error_response("不能删除当前登录账号", 400)
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT role FROM users WHERE id = %s", (uid,))
                target = cur.fetchone()
                if target is None:
                    return error_response("用户不存在", 404)
                if target["role"] == "admin":
                    cur.execute("SELECT COUNT(*) AS c FROM users WHERE role = 'admin'")
                    if cur.fetchone()["c"] <= 1:
                        return error_response("系统至少保留一个管理员", 400)
                cur.execute("DELETE FROM users WHERE id = %s", (uid,))
                log_action(conn, operator, "删除用户", f"user={uid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"删除用户失败：{exc}", 500)


# ---------------------------------------------------------------- 班级管理

@app.route("/api/classes", methods=["GET"])
@role_required("admin", "teacher")
def list_classes():
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                if user["role"] == "admin":
                    cur.execute(
                        "SELECT c.id, c.name, c.head_teacher_id, c.created_at, "
                        "u.real_name AS head_teacher_name "
                        "FROM classes c LEFT JOIN users u ON c.head_teacher_id = u.id "
                        "ORDER BY c.id"
                    )
                else:
                    cur.execute(
                        "SELECT c.id, c.name, c.head_teacher_id, c.created_at, "
                        "u.real_name AS head_teacher_name "
                        "FROM classes c LEFT JOIN users u ON c.head_teacher_id = u.id "
                        "WHERE c.head_teacher_id = %s ORDER BY c.id",
                        (user["id"],),
                    )
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("created_at",))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询班级失败：{exc}", 500)


@app.route("/api/classes", methods=["POST"])
@role_required("admin")
def create_class():
    data = request.get_json(silent=True)
    cleaned, err = validate_class(data)
    if err:
        return error_response(err)
    uid = current_user()["id"]
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO classes (name, head_teacher_id) VALUES (%s, %s)",
                    (cleaned["name"], cleaned["head_teacher_id"]),
                )
                log_action(conn, uid, "新增班级", f"name={cleaned['name']}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True}), 201
    except pymysql.MySQLError as exc:
        return error_response(f"新增班级失败：{exc}", 500)


@app.route("/api/classes/<int:cid>", methods=["PUT"])
@role_required("admin")
def update_class(cid):
    data = request.get_json(silent=True)
    cleaned, err = validate_class(data)
    if err:
        return error_response(err)
    uid = current_user()["id"]
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM classes WHERE id = %s", (cid,))
                if cur.fetchone() is None:
                    return error_response("班级不存在", 404)
                cur.execute(
                    "UPDATE classes SET name = %s, head_teacher_id = %s WHERE id = %s",
                    (cleaned["name"], cleaned["head_teacher_id"], cid),
                )
                log_action(conn, uid, "修改班级", f"class={cid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"更新班级失败：{exc}", 500)


@app.route("/api/classes/<int:cid>", methods=["DELETE"])
@role_required("admin")
def delete_class(cid):
    uid = current_user()["id"]
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM classes WHERE id = %s", (cid,))
                if cur.fetchone() is None:
                    return error_response("班级不存在", 404)
                cur.execute("DELETE FROM classes WHERE id = %s", (cid,))
                log_action(conn, uid, "删除班级", f"class={cid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"删除班级失败：{exc}", 500)


# ---------------------------------------------------------------- 学生管理

def _student_scope_sql(user):
    """返回 (额外条件, 参数)。教师只能看自己班的学生。"""
    if user["role"] == "admin":
        return "", []
    return "s.class_id IN (%s)", []


@app.route("/api/students", methods=["GET"])
@role_required("admin", "teacher")
def list_students():
    user = current_user()
    keyword = request.args.get("keyword", "").strip()
    class_id = request.args.get("class_id", "").strip()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                if user["role"] == "admin":
                    conds, args = [], []
                else:
                    class_ids = get_teacher_class_ids(conn, user["id"])
                    if not class_ids:
                        return jsonify({"ok": True, "data": []})
                    placeholders = ", ".join(["%s"] * len(class_ids))
                    conds = [f"s.class_id IN ({placeholders})"]
                    args = list(class_ids)
                if keyword:
                    conds.append(
                        "(s.name LIKE %s OR c.name LIKE %s OR s.phone LIKE %s OR s.email LIKE %s)"
                    )
                    like = f"%{keyword}%"
                    args.extend([like, like, like, like])
                if class_id:
                    conds.append("s.class_id = %s")
                    args.append(class_id)
                sql = (
                    "SELECT s.id, s.name, s.gender, s.age, s.class_id, s.phone, "
                    "s.email, s.created_at, c.name AS class_name "
                    "FROM students s LEFT JOIN classes c ON s.class_id = c.id"
                )
                if conds:
                    sql += " WHERE " + " AND ".join(conds)
                sql += " ORDER BY s.id DESC"
                cur.execute(sql, args)
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("created_at",))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询学生失败：{exc}", 500)


@app.route("/api/students/export", methods=["GET"])
@role_required("admin", "teacher")
def export_students():
    user = current_user()
    keyword = request.args.get("keyword", "").strip()
    class_id = request.args.get("class_id", "").strip()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                if user["role"] == "admin":
                    conds, args = [], []
                else:
                    class_ids = get_teacher_class_ids(conn, user["id"])
                    if not class_ids:
                        return csv_response("students.csv", ["ID", "姓名", "性别", "年龄", "班级", "电话", "邮箱"], [])
                    placeholders = ", ".join(["%s"] * len(class_ids))
                    conds = [f"s.class_id IN ({placeholders})"]
                    args = list(class_ids)
                if keyword:
                    conds.append(
                        "(s.name LIKE %s OR c.name LIKE %s OR s.phone LIKE %s OR s.email LIKE %s)"
                    )
                    like = f"%{keyword}%"
                    args.extend([like, like, like, like])
                if class_id:
                    conds.append("s.class_id = %s")
                    args.append(class_id)
                sql = (
                    "SELECT s.id, s.name, s.gender, s.age, c.name AS class_name, "
                    "s.phone, s.email FROM students s "
                    "LEFT JOIN classes c ON s.class_id = c.id"
                )
                if conds:
                    sql += " WHERE " + " AND ".join(conds)
                sql += " ORDER BY s.id DESC"
                cur.execute(sql, args)
                rows = cur.fetchall()
        finally:
            conn.close()
        gender_map = {"male": "男", "female": "女", "other": "其他"}
        data = [
            [
                r["id"], r["name"], gender_map.get(r["gender"], r["gender"]),
                r["age"], r["class_name"] or "未分班", r["phone"] or "", r["email"] or "",
            ]
            for r in rows
        ]
        return csv_response("students.csv", ["ID", "姓名", "性别", "年龄", "班级", "电话", "邮箱"], data)
    except pymysql.MySQLError as exc:
        return error_response(f"导出失败：{exc}", 500)


@app.route("/api/students", methods=["POST"])
@role_required("admin", "teacher")
def create_student():
    data = request.get_json(silent=True)
    cleaned, err = validate_student(data)
    if err:
        return error_response(err)
    user = current_user()
    try:
        conn = get_conn()
        try:
            # 教师只能把学生加到自己管理的班级。
            if user["role"] == "teacher":
                class_ids = get_teacher_class_ids(conn, user["id"])
                if cleaned.get("class_id") not in class_ids:
                    return error_response("只能向自己管理的班级添加学生", 403)
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO students (name, gender, age, class_id, phone, email) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        cleaned["name"], cleaned["gender"], cleaned["age"],
                        cleaned["class_id"], cleaned.get("phone", ""),
                        cleaned.get("email", ""),
                    ),
                )
                log_action(conn, user["id"], "新增学生", f"name={cleaned['name']}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True}), 201
    except pymysql.MySQLError as exc:
        return error_response(f"新增学生失败：{exc}", 500)


@app.route("/api/students/<int:sid>", methods=["GET"])
@role_required("admin", "teacher")
def get_student(sid):
    user = current_user()
    try:
        conn = get_conn()
        try:
            if user["role"] == "teacher" and teacher_owns_student(conn, user["id"], sid) is not True:
                return error_response("没有权限查看该学生", 403)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, name, gender, age, class_id, phone, email, created_at "
                    "FROM students WHERE id = %s",
                    (sid,),
                )
                row = cur.fetchone()
                if row is None:
                    return error_response("学生不存在", 404)
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows([row], ("created_at",))[0]})
    except pymysql.MySQLError as exc:
        return error_response(f"查询学生失败：{exc}", 500)


@app.route("/api/students/<int:sid>", methods=["PUT"])
@role_required("admin", "teacher")
def update_student(sid):
    data = request.get_json(silent=True)
    cleaned, err = validate_student(data, partial=True)
    if err:
        return error_response(err)
    user = current_user()
    try:
        conn = get_conn()
        try:
            owns = teacher_owns_student(conn, user["id"], sid) if user["role"] == "teacher" else True
            if user["role"] == "teacher":
                if owns is None:
                    return error_response("学生不存在", 404)
                if owns is False:
                    return error_response("没有权限修改该学生", 403)
                if "class_id" in cleaned and cleaned["class_id"] not in get_teacher_class_ids(conn, user["id"]):
                    return error_response("只能把学生分配到自己的班级", 403)
            if not cleaned:
                return error_response("没有需要更新的字段")
            fields = []
            args = []
            for key in ("name", "gender", "age", "class_id", "phone", "email"):
                if key in cleaned:
                    fields.append(f"{key} = %s")
                    args.append(cleaned[key])
            args.append(sid)
            with conn.cursor() as cur:
                cur.execute(f"UPDATE students SET {', '.join(fields)} WHERE id = %s", args)
                log_action(conn, user["id"], "修改学生", f"student={sid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"更新学生失败：{exc}", 500)


@app.route("/api/students/<int:sid>", methods=["DELETE"])
@role_required("admin", "teacher")
def delete_student(sid):
    user = current_user()
    try:
        conn = get_conn()
        try:
            if user["role"] == "teacher":
                owns = teacher_owns_student(conn, user["id"], sid)
                if owns is None:
                    return error_response("学生不存在", 404)
                if owns is False:
                    return error_response("没有权限删除该学生", 403)
            with conn.cursor() as cur:
                cur.execute("DELETE FROM students WHERE id = %s", (sid,))
                log_action(conn, user["id"], "删除学生", f"student={sid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"删除学生失败：{exc}", 500)


# ---------------------------------------------------------------- 课程管理

@app.route("/api/courses", methods=["GET"])
@role_required("admin", "teacher")
def list_courses():
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                if user["role"] == "admin":
                    cur.execute(
                        "SELECT co.id, co.name, co.teacher_id, co.created_at, "
                        "u.real_name AS teacher_name "
                        "FROM courses co LEFT JOIN users u ON co.teacher_id = u.id "
                        "ORDER BY co.id"
                    )
                else:
                    cur.execute(
                        "SELECT co.id, co.name, co.teacher_id, co.created_at, "
                        "u.real_name AS teacher_name "
                        "FROM courses co LEFT JOIN users u ON co.teacher_id = u.id "
                        "WHERE co.teacher_id = %s ORDER BY co.id",
                        (user["id"],),
                    )
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("created_at",))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询课程失败：{exc}", 500)


@app.route("/api/courses", methods=["POST"])
@role_required("admin", "teacher")
def create_course():
    data = request.get_json(silent=True)
    cleaned, err = validate_course(data)
    if err:
        return error_response(err)
    user = current_user()
    # 教师创建课程时自动归属自己。
    if user["role"] == "teacher":
        cleaned["teacher_id"] = user["id"]
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO courses (name, teacher_id) VALUES (%s, %s)",
                    (cleaned["name"], cleaned["teacher_id"]),
                )
                log_action(conn, user["id"], "新增课程", f"name={cleaned['name']}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True}), 201
    except pymysql.MySQLError as exc:
        return error_response(f"新增课程失败：{exc}", 500)


@app.route("/api/courses/<int:cid>", methods=["PUT"])
@role_required("admin", "teacher")
def update_course(cid):
    data = request.get_json(silent=True)
    cleaned, err = validate_course(data)
    if err:
        return error_response(err)
    user = current_user()
    try:
        conn = get_conn()
        try:
            if user["role"] == "teacher":
                if not teacher_owns_course(conn, user["id"], cid):
                    return error_response("没有权限修改该课程", 403)
                cleaned["teacher_id"] = user["id"]
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM courses WHERE id = %s", (cid,))
                if cur.fetchone() is None:
                    return error_response("课程不存在", 404)
                cur.execute(
                    "UPDATE courses SET name = %s, teacher_id = %s WHERE id = %s",
                    (cleaned["name"], cleaned["teacher_id"], cid),
                )
                log_action(conn, user["id"], "修改课程", f"course={cid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"更新课程失败：{exc}", 500)


@app.route("/api/courses/<int:cid>", methods=["DELETE"])
@role_required("admin", "teacher")
def delete_course(cid):
    user = current_user()
    try:
        conn = get_conn()
        try:
            if user["role"] == "teacher" and not teacher_owns_course(conn, user["id"], cid):
                return error_response("没有权限删除该课程", 403)
            with conn.cursor() as cur:
                cur.execute("DELETE FROM courses WHERE id = %s", (cid,))
                log_action(conn, user["id"], "删除课程", f"course={cid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"删除课程失败：{exc}", 500)


# ---------------------------------------------------------------- 成绩管理

@app.route("/api/scores", methods=["GET"])
@role_required("admin", "teacher")
def list_scores():
    user = current_user()
    course_id = request.args.get("course_id", "").strip()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                sql = (
                    "SELECT sc.id, sc.score, sc.student_id, sc.course_id, sc.created_at, "
                    "s.name AS student_name, c.name AS class_name, co.name AS course_name "
                    "FROM scores sc "
                    "JOIN students s ON sc.student_id = s.id "
                    "LEFT JOIN classes c ON s.class_id = c.id "
                    "JOIN courses co ON sc.course_id = co.id"
                )
                conds, args = [], []
                if user["role"] == "teacher":
                    conds.append("co.teacher_id = %s")
                    args.append(user["id"])
                if course_id:
                    conds.append("sc.course_id = %s")
                    args.append(course_id)
                if conds:
                    sql += " WHERE " + " AND ".join(conds)
                sql += " ORDER BY sc.id DESC"
                cur.execute(sql, args)
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("created_at",))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询成绩失败：{exc}", 500)


@app.route("/api/scores/stats", methods=["GET"])
@role_required("admin", "teacher")
def score_stats():
    user = current_user()
    course_id = request.args.get("course_id", "").strip()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                sql = (
                    "SELECT COUNT(*) AS total, AVG(score) AS avg_score, "
                    "MAX(score) AS max_score, MIN(score) AS min_score, "
                    "SUM(CASE WHEN score >= 60 THEN 1 ELSE 0 END) AS pass_count, "
                    "SUM(CASE WHEN score < 60 THEN 1 ELSE 0 END) AS b1, "
                    "SUM(CASE WHEN score >= 60 AND score < 70 THEN 1 ELSE 0 END) AS b2, "
                    "SUM(CASE WHEN score >= 70 AND score < 80 THEN 1 ELSE 0 END) AS b3, "
                    "SUM(CASE WHEN score >= 80 AND score < 90 THEN 1 ELSE 0 END) AS b4, "
                    "SUM(CASE WHEN score >= 90 THEN 1 ELSE 0 END) AS b5 "
                    "FROM scores sc JOIN courses co ON sc.course_id = co.id"
                )
                conds, args = [], []
                if user["role"] == "teacher":
                    conds.append("co.teacher_id = %s")
                    args.append(user["id"])
                if course_id:
                    conds.append("sc.course_id = %s")
                    args.append(course_id)
                if conds:
                    sql += " WHERE " + " AND ".join(conds)
                cur.execute(sql, args)
                row = cur.fetchone()
        finally:
            conn.close()
        total = row["total"] or 0
        avg = round(float(row["avg_score"]), 1) if row["avg_score"] is not None else 0
        mx = round(float(row["max_score"]), 1) if row["max_score"] is not None else 0
        mn = round(float(row["min_score"]), 1) if row["min_score"] is not None else 0
        pass_count = row["pass_count"] or 0
        pass_rate = round(pass_count / total * 100, 1) if total else 0
        return jsonify({"ok": True, "data": {
            "total": total, "avg_score": avg, "max_score": mx, "min_score": mn,
            "pass_count": pass_count, "pass_rate": pass_rate,
            "b1": row["b1"] or 0, "b2": row["b2"] or 0, "b3": row["b3"] or 0,
            "b4": row["b4"] or 0, "b5": row["b5"] or 0,
        }})
    except pymysql.MySQLError as exc:
        return error_response(f"统计成绩失败：{exc}", 500)


@app.route("/api/scores/export", methods=["GET"])
@role_required("admin", "teacher")
def export_scores():
    user = current_user()
    course_id = request.args.get("course_id", "").strip()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                sql = (
                    "SELECT sc.id, s.name AS student_name, c.name AS class_name, "
                    "co.name AS course_name, sc.score "
                    "FROM scores sc "
                    "JOIN students s ON sc.student_id = s.id "
                    "LEFT JOIN classes c ON s.class_id = c.id "
                    "JOIN courses co ON sc.course_id = co.id"
                )
                conds, args = [], []
                if user["role"] == "teacher":
                    conds.append("co.teacher_id = %s")
                    args.append(user["id"])
                if course_id:
                    conds.append("sc.course_id = %s")
                    args.append(course_id)
                if conds:
                    sql += " WHERE " + " AND ".join(conds)
                sql += " ORDER BY sc.id DESC"
                cur.execute(sql, args)
                rows = cur.fetchall()
        finally:
            conn.close()
        data = [
            [r["id"], r["student_name"], r["class_name"] or "未分班", r["course_name"], r["score"]]
            for r in rows
        ]
        return csv_response("scores.csv", ["ID", "学生", "班级", "课程", "成绩"], data)
    except pymysql.MySQLError as exc:
        return error_response(f"导出失败：{exc}", 500)


@app.route("/api/scores", methods=["POST"])
@role_required("admin", "teacher")
def create_score():
    data = request.get_json(silent=True)
    cleaned, err = validate_score(data)
    if err:
        return error_response(err)
    user = current_user()
    try:
        conn = get_conn()
        try:
            if user["role"] == "teacher" and not teacher_owns_course(conn, user["id"], cleaned["course_id"]):
                return error_response("只能为自己授课的课程录入成绩", 403)
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM students WHERE id = %s", (cleaned["student_id"],))
                if cur.fetchone() is None:
                    return error_response("学生不存在", 404)
                cur.execute("SELECT id FROM courses WHERE id = %s", (cleaned["course_id"],))
                if cur.fetchone() is None:
                    return error_response("课程不存在", 404)
                cur.execute(
                    "INSERT INTO scores (student_id, course_id, score) VALUES (%s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE score = VALUES(score)",
                    (cleaned["student_id"], cleaned["course_id"], cleaned["score"]),
                )
                log_action(
                    conn, user["id"], "录入成绩",
                    f"student={cleaned['student_id']} course={cleaned['course_id']} score={cleaned['score']}",
                )
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True}), 201
    except pymysql.MySQLError as exc:
        return error_response(f"录入成绩失败：{exc}", 500)


@app.route("/api/scores/<int:scid>", methods=["PUT"])
@role_required("admin", "teacher")
def update_score(scid):
    data = request.get_json(silent=True)
    if data is None:
        return error_response("请求体必须是 JSON")
    try:
        score = float(data.get("score"))
    except (TypeError, ValueError):
        return error_response("成绩格式不正确")
    if score < 0 or score > 100:
        return error_response("成绩必须在 0 到 100 之间")
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT course_id FROM scores WHERE id = %s", (scid,)
                )
                row = cur.fetchone()
                if row is None:
                    return error_response("成绩记录不存在", 404)
                if user["role"] == "teacher" and not teacher_owns_course(conn, user["id"], row["course_id"]):
                    return error_response("没有权限修改该成绩", 403)
                cur.execute("UPDATE scores SET score = %s WHERE id = %s", (round(score, 1), scid))
                log_action(conn, user["id"], "修改成绩", f"score_id={scid} score={round(score, 1)}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"修改成绩失败：{exc}", 500)


@app.route("/api/scores/<int:scid>", methods=["DELETE"])
@role_required("admin", "teacher")
def delete_score(scid):
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT course_id FROM scores WHERE id = %s", (scid,))
                row = cur.fetchone()
                if row is None:
                    return error_response("成绩记录不存在", 404)
                if user["role"] == "teacher" and not teacher_owns_course(conn, user["id"], row["course_id"]):
                    return error_response("没有权限删除该成绩", 403)
                cur.execute("DELETE FROM scores WHERE id = %s", (scid,))
                log_action(conn, user["id"], "删除成绩", f"score_id={scid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"删除成绩失败：{exc}", 500)


# ---------------------------------------------------------------- 公告管理

@app.route("/api/announcements", methods=["GET"])
@login_required
def list_announcements():
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT a.id, a.title, a.content, a.author_id, a.created_at, "
                    "u.real_name AS author_name "
                    "FROM announcements a LEFT JOIN users u ON a.author_id = u.id "
                    "ORDER BY a.id DESC"
                )
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("created_at",))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询公告失败：{exc}", 500)


@app.route("/api/announcements", methods=["POST"])
@role_required("admin", "teacher")
def create_announcement():
    data = request.get_json(silent=True)
    cleaned, err = validate_announcement(data)
    if err:
        return error_response(err)
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO announcements (title, content, author_id) VALUES (%s, %s, %s)",
                    (cleaned["title"], cleaned["content"], user["id"]),
                )
                log_action(conn, user["id"], "发布公告", f"title={cleaned['title']}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True}), 201
    except pymysql.MySQLError as exc:
        return error_response(f"发布公告失败：{exc}", 500)


@app.route("/api/announcements/<int:aid>", methods=["DELETE"])
@role_required("admin", "teacher")
def delete_announcement(aid):
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT author_id FROM announcements WHERE id = %s", (aid,))
                row = cur.fetchone()
                if row is None:
                    return error_response("公告不存在", 404)
                if user["role"] == "teacher" and row["author_id"] != user["id"]:
                    return error_response("只能删除自己发布的公告", 403)
                cur.execute("DELETE FROM announcements WHERE id = %s", (aid,))
                log_action(conn, user["id"], "删除公告", f"announcement={aid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"删除公告失败：{exc}", 500)


# ---------------------------------------------------------------- 考勤管理

@app.route("/api/attendance", methods=["GET"])
@role_required("admin", "teacher")
def list_attendance():
    user = current_user()
    class_id = request.args.get("class_id", "").strip()
    att_date = request.args.get("date", "").strip()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                sql = (
                    "SELECT a.id, a.student_id, a.att_date, a.status, a.remark, a.created_at, "
                    "s.name AS student_name, c.name AS class_name, s.class_id "
                    "FROM attendance a "
                    "JOIN students s ON a.student_id = s.id "
                    "LEFT JOIN classes c ON s.class_id = c.id"
                )
                conds, args = [], []
                if user["role"] == "teacher":
                    class_ids = get_teacher_class_ids(conn, user["id"])
                    if not class_ids:
                        return jsonify({"ok": True, "data": []})
                    placeholders = ", ".join(["%s"] * len(class_ids))
                    conds.append(f"s.class_id IN ({placeholders})")
                    args.extend(class_ids)
                if class_id:
                    conds.append("s.class_id = %s")
                    args.append(class_id)
                if att_date:
                    conds.append("a.att_date = %s")
                    args.append(att_date)
                if conds:
                    sql += " WHERE " + " AND ".join(conds)
                sql += " ORDER BY a.att_date DESC, s.id"
                cur.execute(sql, args)
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("att_date", "created_at"))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询考勤失败：{exc}", 500)


@app.route("/api/attendance/batch", methods=["POST"])
@role_required("admin", "teacher")
def batch_attendance():
    data = request.get_json(silent=True) or {}
    att_date = str(data.get("date", "")).strip()
    records = data.get("records")
    try:
        date.fromisoformat(att_date)
    except ValueError:
        return error_response("日期格式不正确，应为 YYYY-MM-DD")
    if not isinstance(records, list) or not records:
        return error_response("考勤记录不能为空")
    user = current_user()
    try:
        conn = get_conn()
        try:
            allowed = None
            if user["role"] == "teacher":
                class_ids = get_teacher_class_ids(conn, user["id"])
                if not class_ids:
                    return error_response("没有可管理的班级", 403)
                placeholders = ", ".join(["%s"] * len(class_ids))
                with conn.cursor() as cur:
                    cur.execute(
                        f"SELECT id FROM students WHERE class_id IN ({placeholders})",
                        class_ids,
                    )
                    allowed = {row["id"] for row in cur.fetchall()}
            with conn.cursor() as cur:
                for rec in records:
                    try:
                        student_id = int(rec.get("student_id"))
                    except (TypeError, ValueError):
                        return error_response("学生 ID 不正确")
                    status = str(rec.get("status", "")).strip()
                    if status not in VALID_ATT_STATUS:
                        return error_response("考勤状态不正确")
                    remark = str(rec.get("remark", "")).strip()[:100]
                    if allowed is not None and student_id not in allowed:
                        return error_response("只能为本班学生录入考勤", 403)
                    cur.execute(
                        "INSERT INTO attendance (student_id, att_date, status, remark) "
                        "VALUES (%s, %s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE status = VALUES(status), remark = VALUES(remark)",
                        (student_id, att_date, status, remark),
                    )
                log_action(conn, user["id"], "录入考勤", f"date={att_date} count={len(records)}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"保存考勤失败：{exc}", 500)


# ---------------------------------------------------------------- 请假审批

@app.route("/api/leave-requests", methods=["GET"])
@login_required
def list_leave_requests():
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                sql = (
                    "SELECT lr.id, lr.student_id, lr.reason, lr.start_date, lr.end_date, "
                    "lr.status, lr.review_note, lr.created_at, lr.reviewed_at, "
                    "s.name AS student_name, c.name AS class_name, "
                    "u.real_name AS reviewer_name "
                    "FROM leave_requests lr "
                    "JOIN students s ON lr.student_id = s.id "
                    "LEFT JOIN classes c ON s.class_id = c.id "
                    "LEFT JOIN users u ON lr.reviewer_id = u.id"
                )
                conds, args = [], []
                if user["role"] == "student":
                    student_id = get_student_id_by_user(conn, user["id"])
                    if student_id is None:
                        return jsonify({"ok": True, "data": []})
                    conds.append("lr.student_id = %s")
                    args.append(student_id)
                elif user["role"] == "teacher":
                    class_ids = get_teacher_class_ids(conn, user["id"])
                    if not class_ids:
                        return jsonify({"ok": True, "data": []})
                    placeholders = ", ".join(["%s"] * len(class_ids))
                    conds.append(f"s.class_id IN ({placeholders})")
                    args.extend(class_ids)
                if conds:
                    sql += " WHERE " + " AND ".join(conds)
                sql += " ORDER BY lr.id DESC"
                cur.execute(sql, args)
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("start_date", "end_date", "created_at", "reviewed_at"))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询请假申请失败：{exc}", 500)


@app.route("/api/leave-requests", methods=["POST"])
@role_required("student")
def create_leave_request():
    data = request.get_json(silent=True)
    cleaned, err = validate_leave(data)
    if err:
        return error_response(err)
    user = current_user()
    try:
        conn = get_conn()
        try:
            student_id = get_student_id_by_user(conn, user["id"])
            if student_id is None:
                return error_response("未找到你的学生档案，请联系管理员", 404)
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO leave_requests (student_id, reason, start_date, end_date) "
                    "VALUES (%s, %s, %s, %s)",
                    (student_id, cleaned["reason"], cleaned["start_date"], cleaned["end_date"]),
                )
                log_action(conn, user["id"], "提交请假", f"student={student_id}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True}), 201
    except pymysql.MySQLError as exc:
        return error_response(f"提交请假失败：{exc}", 500)


@app.route("/api/leave-requests/<int:lid>/approve", methods=["POST"])
@role_required("admin", "teacher")
def approve_leave(lid):
    return _review_leave(lid, "approved")


@app.route("/api/leave-requests/<int:lid>/reject", methods=["POST"])
@role_required("admin", "teacher")
def reject_leave(lid):
    return _review_leave(lid, "rejected")


def _review_leave(lid, status):
    user = current_user()
    data = request.get_json(silent=True) or {}
    note = str(data.get("review_note", "")).strip()[:200]
    action = "审批通过" if status == "approved" else "审批拒绝"
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM leave_requests WHERE id = %s", (lid,))
                req = cur.fetchone()
                if req is None:
                    return error_response("请假申请不存在", 404)
                if req["status"] != "pending":
                    return error_response("该申请已处理，不能重复审批", 400)
                if user["role"] == "teacher":
                    owns = teacher_owns_student(conn, user["id"], req["student_id"])
                    if owns is not True:
                        return error_response("没有权限审批该申请", 403)
                cur.execute(
                    "UPDATE leave_requests SET status = %s, reviewer_id = %s, "
                    "review_note = %s, reviewed_at = NOW() WHERE id = %s",
                    (status, user["id"], note, lid),
                )
                log_action(conn, user["id"], action, f"leave={lid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"审批失败：{exc}", 500)


@app.route("/api/leave-requests/<int:lid>", methods=["DELETE"])
@login_required
def cancel_leave(lid):
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM leave_requests WHERE id = %s", (lid,))
                req = cur.fetchone()
                if req is None:
                    return error_response("请假申请不存在", 404)
                if user["role"] == "student":
                    student_id = get_student_id_by_user(conn, user["id"])
                    if req["student_id"] != student_id:
                        return error_response("没有权限取消该申请", 403)
                    if req["status"] != "pending":
                        return error_response("已处理的申请不能取消", 400)
                elif user["role"] != "admin":
                    return error_response("没有权限执行此操作", 403)
                cur.execute("DELETE FROM leave_requests WHERE id = %s", (lid,))
                log_action(conn, user["id"], "取消请假", f"leave={lid}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"取消请假失败：{exc}", 500)


# ---------------------------------------------------------------- 操作日志

@app.route("/api/audit-logs", methods=["GET"])
@role_required("admin")
def list_audit_logs():
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT a.id, a.action, a.detail, a.created_at, "
                    "u.real_name AS user_name "
                    "FROM audit_logs a LEFT JOIN users u ON a.user_id = u.id "
                    "ORDER BY a.id DESC LIMIT 300"
                )
                rows = cur.fetchall()
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows(rows, ("created_at",))})
    except pymysql.MySQLError as exc:
        return error_response(f"查询日志失败：{exc}", 500)


# ---------------------------------------------------------------- 学生自助服务

@app.route("/api/profile", methods=["GET"])
@role_required("student")
def get_profile():
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT s.id, s.name, s.gender, s.age, s.class_id, s.phone, "
                    "s.email, s.created_at, c.name AS class_name "
                    "FROM students s LEFT JOIN classes c ON s.class_id = c.id "
                    "WHERE s.user_id = %s",
                    (user["id"],),
                )
                row = cur.fetchone()
                if row is None:
                    return error_response("未找到学生档案", 404)
        finally:
            conn.close()
        return jsonify({"ok": True, "data": json_rows([row], ("created_at",))[0]})
    except pymysql.MySQLError as exc:
        return error_response(f"获取个人信息失败：{exc}", 500)


@app.route("/api/profile", methods=["PUT"])
@role_required("student")
def update_profile():
    data = request.get_json(silent=True)
    # 学生只能修改自己的基础信息，不能改班级。
    data = data or {}
    data.pop("class_id", None)
    cleaned, err = validate_student(data, partial=True)
    if err:
        return error_response(err)
    if not cleaned:
        return error_response("没有需要更新的字段")
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM students WHERE user_id = %s", (user["id"],))
                row = cur.fetchone()
                if row is None:
                    return error_response("未找到学生档案", 404)
                fields = []
                args = []
                for key in ("name", "gender", "age", "phone", "email"):
                    if key in cleaned:
                        fields.append(f"{key} = %s")
                        args.append(cleaned[key])
                args.append(row["id"])
                cur.execute(f"UPDATE students SET {', '.join(fields)} WHERE id = %s", args)
                log_action(conn, user["id"], "修改个人信息", f"student={row['id']}")
            conn.commit()
        finally:
            conn.close()
        return jsonify({"ok": True})
    except pymysql.MySQLError as exc:
        return error_response(f"更新个人信息失败：{exc}", 500)


@app.route("/api/my-scores", methods=["GET"])
@role_required("student")
def my_scores():
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT co.name AS course_name, sc.score, sc.created_at "
                    "FROM scores sc JOIN courses co ON sc.course_id = co.id "
                    "WHERE sc.student_id = %s ORDER BY sc.score DESC",
                    (get_student_id_by_user(conn, user["id"]),),
                )
                items = cur.fetchall()
        finally:
            conn.close()
        items = json_rows(items, ("created_at",))
        if items:
            scores = [float(i["score"]) for i in items]
            avg = round(sum(scores) / len(scores), 1)
            mx = max(scores)
            mn = min(scores)
        else:
            avg = mx = mn = 0
        return jsonify({"ok": True, "data": {
            "items": items, "avg_score": avg, "max_score": mx, "min_score": mn,
        }})
    except pymysql.MySQLError as exc:
        return error_response(f"查询成绩失败：{exc}", 500)


@app.route("/api/my-attendance", methods=["GET"])
@role_required("student")
def my_attendance():
    user = current_user()
    try:
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT att_date, status, remark, created_at FROM attendance "
                    "WHERE student_id = %s ORDER BY att_date DESC",
                    (get_student_id_by_user(conn, user["id"]),),
                )
                items = cur.fetchall()
        finally:
            conn.close()
        items = json_rows(items, ("att_date", "created_at"))
        counts = {"present": 0, "late": 0, "leave": 0, "absent": 0}
        for i in items:
            if i["status"] in counts:
                counts[i["status"]] += 1
        return jsonify({"ok": True, "data": {"items": items, "counts": counts}})
    except pymysql.MySQLError as exc:
        return error_response(f"查询考勤失败：{exc}", 500)


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
