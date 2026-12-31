# -*- coding: utf-8 -*-
"""学生管理系统后端（Flask + SQLAlchemy ORM + MySQL）

本文件是 SQLAlchemy ORM 版本，功能与 app.py 完全一致：
角色：admin（管理员）/ teacher（教师）/ student（学生）
功能：注册登录、修改密码、仪表盘统计、用户管理、班级管理、学生管理、
      课程管理、成绩管理、成绩统计、公告管理、考勤管理、请假审批、
      学生自助服务、CSV 导出、操作日志。

数据访问全部使用 SQLAlchemy ORM，不拼接 SQL 字符串。
"""
import csv
import io
import os
import re
from contextlib import contextmanager
from datetime import date, datetime
from functools import wraps

from flask import Flask, Response, jsonify, request, session
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    create_engine,
    func,
    or_,
    select,
    text,
)
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import declarative_base, sessionmaker
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__, static_folder="static", static_url_path="")
try:
    app.json.ensure_ascii = False
except AttributeError:
    pass

# 会话签名密钥：生产环境务必通过环境变量 SECRET_KEY 设置。
app.secret_key = os.getenv("SECRET_KEY", "dev-secret-key-change-me")

# 数据库连接配置：默认使用本地开发配置，可通过环境变量覆盖。
DB_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("MYSQL_PORT", "3306"))
DB_USER = os.getenv("MYSQL_USER", "root")
DB_PASSWORD = os.getenv("MYSQL_PASSWORD", "123456")
DB_NAME = os.getenv("MYSQL_DATABASE", "student_db")

VALID_GENDERS = {"male", "female", "other"}
VALID_ROLES = {"admin", "teacher", "student"}
VALID_ATT_STATUS = {"present", "late", "leave", "absent"}
VALID_LEAVE_STATUS = {"pending", "approved", "rejected"}
DEFAULT_ADMIN = {"username": "admin", "password": "admin123", "real_name": "系统管理员"}

# ------------------------------------------------------------------ ORM 引擎

def _build_engine(database=None):
    url = URL.create(
        "mysql+pymysql",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
        database=database,
        query={"charset": "utf8mb4"},
    )
    return create_engine(url, pool_pre_ping=True, pool_recycle=3600, echo=False)


engine = _build_engine(DB_NAME)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base = declarative_base()


# ------------------------------------------------------------------ ORM 模型

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    real_name = Column(String(50), nullable=False)
    role = Column(String(20), nullable=False, default="teacher")
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


class SchoolClass(Base):
    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False)
    head_teacher_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False)
    gender = Column(String(10), nullable=False, default="other")
    age = Column(Integer, nullable=False, default=0)
    class_id = Column(
        Integer, ForeignKey("classes.id", ondelete="SET NULL"), nullable=True
    )
    phone = Column(String(20), default="")
    email = Column(String(100), default="")
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False)
    teacher_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


class Score(Base):
    __tablename__ = "scores"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False
    )
    course_id = Column(
        Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    score = Column(Numeric(5, 1), nullable=False)
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


class Announcement(Base):
    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(100), nullable=False)
    content = Column(Text, nullable=False)
    author_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


class Attendance(Base):
    __tablename__ = "attendance"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False
    )
    att_date = Column(Date, nullable=False)
    status = Column(String(10), nullable=False, default="present")
    remark = Column(String(100), default="")
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


class LeaveRequest(Base):
    __tablename__ = "leave_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False
    )
    reason = Column(String(200), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    status = Column(String(10), nullable=False, default="pending")
    reviewer_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    review_note = Column(String(200), default="")
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))
    reviewed_at = Column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action = Column(String(50), nullable=False)
    detail = Column(String(255), default="")
    created_at = Column(DateTime, server_default=text("CURRENT_TIMESTAMP"))


# ------------------------------------------------------------------ 会话管理

@contextmanager
def db_session():
    """提供一个自动提交/回滚/关闭的 ORM 会话。"""
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


# ------------------------------------------------------------------ 数据库初始化

def _ensure_column(conn, table, column, ddl):
    """表里缺列时执行 DDL（幂等迁移）。"""
    exists = conn.execute(
        text(
            "SELECT COUNT(*) AS cnt FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = :db AND TABLE_NAME = :tbl AND COLUMN_NAME = :col"
        ),
        {"db": DB_NAME, "tbl": table, "col": column},
    ).scalar()
    if not exists:
        conn.execute(text(ddl))


def init_db():
    """初始化数据库和表（幂等，可重复执行），并内置默认管理员。"""
    admin_engine = _build_engine()
    try:
        with admin_engine.connect() as conn:
            conn.execute(
                text(
                    "CREATE DATABASE IF NOT EXISTS `%s` "
                    "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci" % DB_NAME
                )
            )
            conn.commit()
    finally:
        admin_engine.dispose()

    # 建表（已存在则跳过）。
    Base.metadata.create_all(engine)

    # 兼容旧版本数据库：给 students 补 class_id / user_id 列。
    with engine.connect() as conn:
        _ensure_column(
            conn, "students", "class_id",
            "ALTER TABLE students ADD COLUMN class_id INT NULL",
        )
        _ensure_column(
            conn, "students", "user_id",
            "ALTER TABLE students ADD COLUMN user_id INT NULL",
        )
        conn.commit()

    # 内置默认管理员（仅当 users 表为空时）。
    with db_session() as s:
        if s.scalar(select(func.count()).select_from(User)) == 0:
            s.add(
                User(
                    username=DEFAULT_ADMIN["username"],
                    password_hash=generate_password_hash(DEFAULT_ADMIN["password"]),
                    real_name=DEFAULT_ADMIN["real_name"],
                    role="admin",
                )
            )


# ------------------------------------------------------------------ 工具函数

@app.route("/")
def index():
    return app.send_static_file("index.html")


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "status": "ok", "time": datetime.now().isoformat()})


def error_response(message, status=400):
    return jsonify({"ok": False, "message": message}), status


def dstr(value):
    """把 date/datetime 转成字符串，避免 JSON 序列化问题。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    return value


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


def log_action(s, user_id, action, detail=""):
    """在已有会话内记录一条操作日志（失败不影响主流程）。"""
    try:
        s.add(AuditLog(user_id=user_id, action=action, detail=str(detail)[:255]))
    except Exception:
        pass


def get_teacher_class_ids(s, user_id):
    """返回某教师担任班主任的班级 id 列表。"""
    return [
        c.id
        for c in s.scalars(
            select(SchoolClass).where(SchoolClass.head_teacher_id == user_id)
        )
    ]


def get_teacher_course_ids(s, user_id):
    """返回某教师授课的课程 id 列表。"""
    return [
        c.id
        for c in s.scalars(select(Course).where(Course.teacher_id == user_id))
    ]


def get_teacher_student_ids(s, user_id):
    """返回某教师名下班级的所有学生 id 列表。"""
    class_ids = get_teacher_class_ids(s, user_id)
    if not class_ids:
        return []
    return [
        st.id
        for st in s.scalars(select(Student).where(Student.class_id.in_(class_ids)))
    ]


def teacher_owns_course(s, user_id, course_id):
    course = s.get(Course, course_id)
    return course is not None and course.teacher_id == user_id


def teacher_owns_student(s, user_id, student_id):
    """返回 True（拥有）/ False（不拥有）/ None（学生不存在）。"""
    st = s.get(Student, student_id)
    if st is None:
        return None
    if st.class_id is None:
        return False
    return st.class_id in get_teacher_class_ids(s, user_id)


def get_student_id_by_user(s, user_id):
    """根据登录用户 id 查询对应学生档案 id，无则返回 None。"""
    st = s.scalar(select(Student).where(Student.user_id == user_id))
    return st.id if st else None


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


# ------------------------------------------------------------------ 校验函数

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
        "start_date": start,
        "end_date": end,
    }, None


# ------------------------------------------------------------------ 认证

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
        with db_session() as s:
            user = User(
                username=cleaned["username"],
                password_hash=cleaned["password_hash"],
                real_name=cleaned["real_name"],
                role=role,
            )
            s.add(user)
            s.flush()  # 拿到自增 id
            if role == "student":
                s.add(
                    Student(
                        name=cleaned["real_name"],
                        gender="other",
                        age=0,
                        class_id=None,
                        phone="",
                        email="",
                        user_id=user.id,
                    )
                )
        return jsonify({"ok": True}), 201
    except IntegrityError:
        return error_response("用户名已存在", 409)
    except Exception as exc:
        return error_response(f"注册失败：{exc}", 500)


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        return error_response("用户名和密码不能为空")
    with db_session() as s:
        user = s.scalar(select(User).where(User.username == username))
        if user is None or not check_password_hash(user.password_hash, password):
            return error_response("用户名或密码错误", 401)
        session["user_id"] = user.id
        session["role"] = user.role
        return jsonify({
            "ok": True,
            "data": {
                "id": user.id,
                "username": user.username,
                "real_name": user.real_name,
                "role": user.role,
            },
        })


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/auth/me", methods=["GET"])
def me():
    user = current_user()
    if user is None:
        return jsonify({"ok": True, "data": None})
    with db_session() as s:
        row = s.get(User, user["id"])
        return jsonify({
            "ok": True,
            "data": {
                "id": row.id,
                "username": row.username,
                "real_name": row.real_name,
                "role": row.role,
            },
        })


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
    with db_session() as s:
        user = s.get(User, uid)
        if user is None or not check_password_hash(user.password_hash, old):
            return error_response("旧密码错误", 401)
        user.password_hash = generate_password_hash(new)
        log_action(s, uid, "修改密码", f"user={uid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ 仪表盘

@app.route("/api/dashboard")
@login_required
def dashboard():
    user = current_user()
    uid = user["id"]
    role = user["role"]

    with db_session() as s:
        data = {
            "student_count": 0,
            "class_count": 0,
            "course_count": 0,
            "teacher_count": 0,
            "score_count": 0,
            "announcement_count": 0,
            "today_attendance_count": 0,
            "pending_leave_count": 0,
            "avg_score": 0,
            "attendance_count": 0,
        }

        if role == "admin":
            data["student_count"] = s.scalar(select(func.count()).select_from(Student)) or 0
            data["class_count"] = s.scalar(select(func.count()).select_from(SchoolClass)) or 0
            data["course_count"] = s.scalar(select(func.count()).select_from(Course)) or 0
            data["teacher_count"] = s.scalar(
                select(func.count()).select_from(User).where(User.role == "teacher")
            ) or 0
            data["score_count"] = s.scalar(select(func.count()).select_from(Score)) or 0
            data["announcement_count"] = s.scalar(select(func.count()).select_from(Announcement)) or 0
            data["today_attendance_count"] = s.scalar(
                select(func.count()).select_from(Attendance).where(Attendance.att_date == date.today())
            ) or 0
            data["pending_leave_count"] = s.scalar(
                select(func.count()).select_from(LeaveRequest).where(LeaveRequest.status == "pending")
            ) or 0

        elif role == "teacher":
            class_ids = get_teacher_class_ids(s, uid)
            course_ids = get_teacher_course_ids(s, uid)
            data["class_count"] = len(class_ids)
            data["course_count"] = len(course_ids)
            if class_ids:
                data["student_count"] = s.scalar(
                    select(func.count()).select_from(Student).where(Student.class_id.in_(class_ids))
                ) or 0
            if course_ids:
                data["score_count"] = s.scalar(
                    select(func.count()).select_from(Score).where(Score.course_id.in_(course_ids))
                ) or 0
            data["announcement_count"] = s.scalar(select(func.count()).select_from(Announcement)) or 0
            if class_ids:
                student_ids = get_teacher_student_ids(s, uid)
                if student_ids:
                    data["pending_leave_count"] = s.scalar(
                        select(func.count()).select_from(LeaveRequest)
                        .where(LeaveRequest.student_id.in_(student_ids), LeaveRequest.status == "pending")
                    ) or 0

        else:  # student
            sid = get_student_id_by_user(s, uid)
            if sid:
                data["score_count"] = s.scalar(
                    select(func.count()).select_from(Score).where(Score.student_id == sid)
                ) or 0
                avg = s.scalar(
                    select(func.avg(Score.score)).where(Score.student_id == sid)
                )
                data["avg_score"] = round(float(avg), 1) if avg is not None else 0
                data["attendance_count"] = s.scalar(
                    select(func.count()).select_from(Attendance).where(Attendance.student_id == sid)
                ) or 0
                data["pending_leave_count"] = s.scalar(
                    select(func.count()).select_from(LeaveRequest)
                    .where(LeaveRequest.student_id == sid, LeaveRequest.status == "pending")
                ) or 0
            data["announcement_count"] = s.scalar(select(func.count()).select_from(Announcement)) or 0

        return jsonify({"ok": True, "data": data})


# ------------------------------------------------------------------ 用户管理

@app.route("/api/users", methods=["GET"])
@role_required("admin")
def list_users():
    with db_session() as s:
        users = s.scalars(select(User).order_by(User.id)).all()
        data = [
            {
                "id": u.id,
                "username": u.username,
                "real_name": u.real_name,
                "role": u.role,
                "created_at": dstr(u.created_at),
            }
            for u in users
        ]
    return jsonify({"ok": True, "data": data})


@app.route("/api/users", methods=["POST"])
@role_required("admin")
def create_user():
    data = request.get_json(silent=True)
    cleaned, err = validate_user(data)
    if err:
        return error_response(err)
    if "password_hash" not in cleaned:
        return error_response("密码不能为空")
    role = cleaned.get("role", "teacher")
    try:
        with db_session() as s:
            user = User(
                username=cleaned["username"],
                password_hash=cleaned["password_hash"],
                real_name=cleaned["real_name"],
                role=role,
            )
            s.add(user)
            s.flush()
            if role == "student":
                s.add(
                    Student(
                        name=cleaned["real_name"], gender="other", age=0,
                        class_id=None, phone="", email="", user_id=user.id,
                    )
                )
            log_action(s, current_user()["id"], "新增用户", f"username={user.username}")
        return jsonify({"ok": True}), 201
    except IntegrityError:
        return error_response("用户名已存在", 409)
    except Exception as exc:
        return error_response(f"新增用户失败：{exc}", 500)


@app.route("/api/users/<int:uid>", methods=["PUT"])
@role_required("admin")
def update_user(uid):
    data = request.get_json(silent=True)
    cleaned, err = validate_user(data, partial=True)
    if err:
        return error_response(err)
    with db_session() as s:
        user = s.get(User, uid)
        if user is None:
            return error_response("用户不存在", 404)
        if "username" in cleaned:
            user.username = cleaned["username"]
        if "real_name" in cleaned:
            user.real_name = cleaned["real_name"]
        if "password_hash" in cleaned:
            user.password_hash = cleaned["password_hash"]
        if "role" in cleaned:
            user.role = cleaned["role"]
        log_action(s, current_user()["id"], "修改用户", f"user={uid}")
    return jsonify({"ok": True})


@app.route("/api/users/<int:uid>", methods=["DELETE"])
@role_required("admin")
def delete_user(uid):
    with db_session() as s:
        user = s.get(User, uid)
        if user is None:
            return error_response("用户不存在", 404)
        # 删除关联的学生档案，再删用户。
        for st in s.scalars(select(Student).where(Student.user_id == uid)).all():
            s.delete(st)
        s.delete(user)
        log_action(s, current_user()["id"], "删除用户", f"user={uid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ 班级管理

@app.route("/api/classes", methods=["GET"])
@login_required
def list_classes():
    with db_session() as s:
        rows = s.execute(
            select(SchoolClass, User.real_name)
            .outerjoin(User, User.id == SchoolClass.head_teacher_id)
            .order_by(SchoolClass.id)
        ).all()
        data = [
            {
                "id": c.id,
                "name": c.name,
                "head_teacher_id": c.head_teacher_id,
                "head_teacher_name": tname,
                "created_at": dstr(c.created_at),
            }
            for c, tname in rows
        ]
    return jsonify({"ok": True, "data": data})


@app.route("/api/classes", methods=["POST"])
@role_required("admin")
def create_class():
    data = request.get_json(silent=True)
    cleaned, err = validate_class(data)
    if err:
        return error_response(err)
    with db_session() as s:
        s.add(SchoolClass(**cleaned))
        log_action(s, current_user()["id"], "新增班级", f"name={cleaned['name']}")
    return jsonify({"ok": True}), 201


@app.route("/api/classes/<int:cid>", methods=["PUT"])
@role_required("admin")
def update_class(cid):
    data = request.get_json(silent=True)
    cleaned, err = validate_class(data)
    if err:
        return error_response(err)
    with db_session() as s:
        cls = s.get(SchoolClass, cid)
        if cls is None:
            return error_response("班级不存在", 404)
        cls.name = cleaned["name"]
        cls.head_teacher_id = cleaned["head_teacher_id"]
        log_action(s, current_user()["id"], "修改班级", f"class={cid}")
    return jsonify({"ok": True})


@app.route("/api/classes/<int:cid>", methods=["DELETE"])
@role_required("admin")
def delete_class(cid):
    with db_session() as s:
        cls = s.get(SchoolClass, cid)
        if cls is None:
            return error_response("班级不存在", 404)
        s.delete(cls)
        log_action(s, current_user()["id"], "删除班级", f"class={cid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ 学生管理

def _student_dict(s, st):
    cname = None
    if st.class_id:
        c = s.get(SchoolClass, st.class_id)
        cname = c.name if c else None
    return {
        "id": st.id,
        "name": st.name,
        "gender": st.gender,
        "age": st.age,
        "class_id": st.class_id,
        "class_name": cname,
        "phone": st.phone or "",
        "email": st.email or "",
        "user_id": st.user_id,
    }


@app.route("/api/students", methods=["GET"])
@login_required
def list_students():
    user = current_user()
    keyword = (request.args.get("keyword") or "").strip()
    class_id = request.args.get("class_id") or ""

    with db_session() as s:
        stmt = select(Student)
        if user["role"] == "teacher":
            class_ids = get_teacher_class_ids(s, user["id"])
            if not class_ids:
                return jsonify({"ok": True, "data": []})
            stmt = stmt.where(Student.class_id.in_(class_ids))
        elif user["role"] == "student":
            sid = get_student_id_by_user(s, user["id"])
            stmt = stmt.where(Student.id == sid)

        if keyword:
            like = f"%{keyword}%"
            stmt = stmt.where(
                or_(
                    Student.name.like(like),
                    Student.phone.like(like),
                    Student.email.like(like),
                )
            )
        if class_id:
            try:
                stmt = stmt.where(Student.class_id == int(class_id))
            except ValueError:
                pass

        students = s.scalars(stmt.order_by(Student.id)).all()
        data = [_student_dict(s, st) for st in students]
    return jsonify({"ok": True, "data": data})


@app.route("/api/students", methods=["POST"])
@role_required("admin", "teacher")
def create_student():
    data = request.get_json(silent=True)
    cleaned, err = validate_student(data)
    if err:
        return error_response(err)
    user = current_user()
    with db_session() as s:
        if user["role"] == "teacher" and cleaned.get("class_id"):
            if cleaned["class_id"] not in get_teacher_class_ids(s, user["id"]):
                return error_response("只能向自己班级添加学生", 403)
        st = Student(**cleaned)
        s.add(st)
        s.flush()
        log_action(s, user["id"], "新增学生", f"student={st.id}")
    return jsonify({"ok": True}), 201


@app.route("/api/students/<int:sid>", methods=["GET"])
@login_required
def get_student(sid):
    user = current_user()
    with db_session() as s:
        st = s.get(Student, sid)
        if st is None:
            return error_response("学生不存在", 404)
        if user["role"] == "teacher":
            if teacher_owns_student(s, user["id"], sid) is not True:
                return error_response("没有权限查看该学生", 403)
        elif user["role"] == "student":
            if get_student_id_by_user(s, user["id"]) != sid:
                return error_response("没有权限查看该学生", 403)
        return jsonify({"ok": True, "data": _student_dict(s, st)})


@app.route("/api/students/<int:sid>", methods=["PUT"])
@role_required("admin", "teacher")
def update_student(sid):
    data = request.get_json(silent=True)
    cleaned, err = validate_student(data, partial=True)
    if err:
        return error_response(err)
    user = current_user()
    with db_session() as s:
        st = s.get(Student, sid)
        if st is None:
            return error_response("学生不存在", 404)
        if user["role"] == "teacher":
            if teacher_owns_student(s, user["id"], sid) is not True:
                return error_response("没有权限修改该学生", 403)
            if "class_id" in cleaned and cleaned["class_id"] is not None:
                if cleaned["class_id"] not in get_teacher_class_ids(s, user["id"]):
                    return error_response("只能把学生分配到自己的班级", 403)
        for k, v in cleaned.items():
            setattr(st, k, v)
        log_action(s, user["id"], "修改学生", f"student={sid}")
    return jsonify({"ok": True})


@app.route("/api/students/<int:sid>", methods=["DELETE"])
@role_required("admin", "teacher")
def delete_student(sid):
    user = current_user()
    with db_session() as s:
        st = s.get(Student, sid)
        if st is None:
            return error_response("学生不存在", 404)
        if user["role"] == "teacher":
            if teacher_owns_student(s, user["id"], sid) is not True:
                return error_response("没有权限删除该学生", 403)
        s.delete(st)
        log_action(s, user["id"], "删除学生", f"student={sid}")
    return jsonify({"ok": True})


@app.route("/api/students/export")
@login_required
def export_students():
    user = current_user()
    keyword = (request.args.get("keyword") or "").strip()
    class_id = request.args.get("class_id") or ""

    with db_session() as s:
        stmt = select(Student)
        if user["role"] == "teacher":
            class_ids = get_teacher_class_ids(s, user["id"])
            if not class_ids:
                return csv_response("students.csv", ["ID", "姓名", "性别", "年龄", "班级", "电话", "邮箱"], [])
            stmt = stmt.where(Student.class_id.in_(class_ids))
        if keyword:
            like = f"%{keyword}%"
            stmt = stmt.where(or_(Student.name.like(like), Student.phone.like(like), Student.email.like(like)))
        if class_id:
            try:
                stmt = stmt.where(Student.class_id == int(class_id))
            except ValueError:
                pass
        students = s.scalars(stmt.order_by(Student.id)).all()

        gender_label = {"male": "男", "female": "女", "other": "其他"}
        rows = []
        for st in students:
            cname = None
            if st.class_id:
                c = s.get(SchoolClass, st.class_id)
                cname = c.name if c else None
            rows.append([st.id, st.name, gender_label.get(st.gender, st.gender), st.age, cname or "", st.phone or "", st.email or ""])

    return csv_response("students.csv", ["ID", "姓名", "性别", "年龄", "班级", "电话", "邮箱"], rows)


# ------------------------------------------------------------------ 课程管理

@app.route("/api/courses", methods=["GET"])
@login_required
def list_courses():
    user = current_user()
    with db_session() as s:
        stmt = select(Course, User.real_name).outerjoin(User, User.id == Course.teacher_id)
        if user["role"] == "teacher":
            stmt = stmt.where(Course.teacher_id == user["id"])
        rows = s.execute(stmt.order_by(Course.id)).all()
        data = [
            {
                "id": c.id,
                "name": c.name,
                "teacher_id": c.teacher_id,
                "teacher_name": tname,
                "created_at": dstr(c.created_at),
            }
            for c, tname in rows
        ]
    return jsonify({"ok": True, "data": data})


@app.route("/api/courses", methods=["POST"])
@role_required("admin", "teacher")
def create_course():
    data = request.get_json(silent=True)
    cleaned, err = validate_course(data)
    if err:
        return error_response(err)
    user = current_user()
    with db_session() as s:
        if user["role"] == "teacher":
            cleaned["teacher_id"] = user["id"]
        s.add(Course(**cleaned))
        log_action(s, user["id"], "新增课程", f"name={cleaned['name']}")
    return jsonify({"ok": True}), 201


@app.route("/api/courses/<int:cid>", methods=["PUT"])
@role_required("admin", "teacher")
def update_course(cid):
    data = request.get_json(silent=True)
    cleaned, err = validate_course(data)
    if err:
        return error_response(err)
    user = current_user()
    with db_session() as s:
        course = s.get(Course, cid)
        if course is None:
            return error_response("课程不存在", 404)
        if user["role"] == "teacher" and not teacher_owns_course(s, user["id"], cid):
            return error_response("没有权限修改该课程", 403)
        course.name = cleaned["name"]
        if user["role"] == "admin":
            course.teacher_id = cleaned["teacher_id"]
        log_action(s, user["id"], "修改课程", f"course={cid}")
    return jsonify({"ok": True})


@app.route("/api/courses/<int:cid>", methods=["DELETE"])
@role_required("admin", "teacher")
def delete_course(cid):
    user = current_user()
    with db_session() as s:
        course = s.get(Course, cid)
        if course is None:
            return error_response("课程不存在", 404)
        if user["role"] == "teacher" and not teacher_owns_course(s, user["id"], cid):
            return error_response("没有权限删除该课程", 403)
        s.delete(course)
        log_action(s, user["id"], "删除课程", f"course={cid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ 成绩管理

def _score_query(s, user):
    stmt = (
        select(Score, Student.name, SchoolClass.name, Course.name)
        .join(Student, Student.id == Score.student_id)
        .outerjoin(SchoolClass, SchoolClass.id == Student.class_id)
        .join(Course, Course.id == Score.course_id)
    )
    if user["role"] == "teacher":
        course_ids = get_teacher_course_ids(s, user["id"])
        if not course_ids:
            return None
        stmt = stmt.where(Score.course_id.in_(course_ids))
    return stmt


def _score_dict(sc, sname, cname, coname):
    return {
        "id": sc.id,
        "student_id": sc.student_id,
        "student_name": sname,
        "class_name": cname,
        "course_id": sc.course_id,
        "course_name": coname,
        "score": float(sc.score),
        "created_at": dstr(sc.created_at),
    }


@app.route("/api/scores", methods=["GET"])
@login_required
def list_scores():
    user = current_user()
    course_id = request.args.get("course_id") or ""
    with db_session() as s:
        stmt = _score_query(s, user)
        if stmt is None:
            return jsonify({"ok": True, "data": []})
        if course_id:
            try:
                stmt = stmt.where(Score.course_id == int(course_id))
            except ValueError:
                pass
        rows = s.execute(stmt.order_by(Score.id)).all()
        data = [_score_dict(sc, sname, cname, coname) for sc, sname, cname, coname in rows]
    return jsonify({"ok": True, "data": data})


@app.route("/api/scores", methods=["POST"])
@role_required("admin", "teacher")
def create_score():
    data = request.get_json(silent=True)
    cleaned, err = validate_score(data)
    if err:
        return error_response(err)
    user = current_user()
    with db_session() as s:
        if user["role"] == "teacher" and not teacher_owns_course(s, user["id"], cleaned["course_id"]):
            return error_response("只能为自己授课的课程录入成绩", 403)
        existing = s.scalar(
            select(Score).where(
                Score.student_id == cleaned["student_id"],
                Score.course_id == cleaned["course_id"],
            )
        )
        if existing:
            existing.score = cleaned["score"]
        else:
            s.add(Score(**cleaned))
        log_action(s, user["id"], "录入成绩", f"student={cleaned['student_id']},course={cleaned['course_id']}")
    return jsonify({"ok": True}), 201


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
    with db_session() as s:
        sc = s.get(Score, scid)
        if sc is None:
            return error_response("成绩记录不存在", 404)
        if user["role"] == "teacher" and not teacher_owns_course(s, user["id"], sc.course_id):
            return error_response("没有权限修改该成绩", 403)
        sc.score = round(score, 1)
        log_action(s, user["id"], "修改成绩", f"score={scid}")
    return jsonify({"ok": True})


@app.route("/api/scores/<int:scid>", methods=["DELETE"])
@role_required("admin", "teacher")
def delete_score(scid):
    user = current_user()
    with db_session() as s:
        sc = s.get(Score, scid)
        if sc is None:
            return error_response("成绩记录不存在", 404)
        if user["role"] == "teacher" and not teacher_owns_course(s, user["id"], sc.course_id):
            return error_response("没有权限删除该成绩", 403)
        s.delete(sc)
        log_action(s, user["id"], "删除成绩", f"score={scid}")
    return jsonify({"ok": True})


@app.route("/api/scores/stats")
@login_required
def score_stats():
    user = current_user()
    course_id = request.args.get("course_id") or ""
    with db_session() as s:
        stmt = select(Score)
        if user["role"] == "teacher":
            course_ids = get_teacher_course_ids(s, user["id"])
            if not course_ids:
                return jsonify({"ok": True, "data": {}})
            stmt = stmt.where(Score.course_id.in_(course_ids))
        if course_id:
            try:
                stmt = stmt.where(Score.course_id == int(course_id))
            except ValueError:
                pass
        scores = s.scalars(stmt).all()
        vals = [float(x.score) for x in scores]
        cnt = len(vals)
        avg = round(sum(vals) / cnt, 1) if cnt else 0
        mx = round(max(vals), 1) if cnt else 0
        mn = round(min(vals), 1) if cnt else 0
        pass_cnt = sum(1 for v in vals if v >= 60)
        data = {
            "count": cnt,
            "avg_score": avg,
            "max_score": mx,
            "min_score": mn,
            "highest": mx,
            "lowest": mn,
            "pass_count": pass_cnt,
            "pass_rate": round(pass_cnt / cnt * 100, 1) if cnt else 0,
        }
    return jsonify({"ok": True, "data": data})


@app.route("/api/scores/export")
@login_required
def export_scores():
    user = current_user()
    course_id = request.args.get("course_id") or ""
    with db_session() as s:
        stmt = _score_query(s, user)
        if stmt is None:
            return csv_response("scores.csv", ["ID", "学生", "班级", "课程", "成绩"], [])
        if course_id:
            try:
                stmt = stmt.where(Score.course_id == int(course_id))
            except ValueError:
                pass
        rows = s.execute(stmt.order_by(Score.id)).all()
        out = [[sc.id, sname, cname or "", coname, float(sc.score)] for sc, sname, cname, coname in rows]
    return csv_response("scores.csv", ["ID", "学生", "班级", "课程", "成绩"], out)


# ------------------------------------------------------------------ 公告管理

@app.route("/api/announcements", methods=["GET"])
@login_required
def list_announcements():
    with db_session() as s:
        rows = s.execute(
            select(Announcement, User.real_name)
            .outerjoin(User, User.id == Announcement.author_id)
            .order_by(Announcement.id.desc())
        ).all()
        data = [
            {
                "id": a.id,
                "title": a.title,
                "content": a.content,
                "author_id": a.author_id,
                "author_name": aname,
                "created_at": dstr(a.created_at),
            }
            for a, aname in rows
        ]
    return jsonify({"ok": True, "data": data})


@app.route("/api/announcements", methods=["POST"])
@role_required("admin", "teacher")
def create_announcement():
    data = request.get_json(silent=True)
    cleaned, err = validate_announcement(data)
    if err:
        return error_response(err)
    user = current_user()
    with db_session() as s:
        a = Announcement(title=cleaned["title"], content=cleaned["content"], author_id=user["id"])
        s.add(a)
        s.flush()
        log_action(s, user["id"], "发布公告", f"announcement={a.id}")
    return jsonify({"ok": True}), 201


@app.route("/api/announcements/<int:aid>", methods=["DELETE"])
@role_required("admin", "teacher")
def delete_announcement(aid):
    user = current_user()
    with db_session() as s:
        a = s.get(Announcement, aid)
        if a is None:
            return error_response("公告不存在", 404)
        if user["role"] == "teacher" and a.author_id != user["id"]:
            return error_response("只能删除自己发布的公告", 403)
        s.delete(a)
        log_action(s, user["id"], "删除公告", f"announcement={aid}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ 考勤管理

@app.route("/api/attendance", methods=["GET"])
@login_required
def list_attendance():
    user = current_user()
    class_id = request.args.get("class_id") or ""
    att_date = request.args.get("att_date") or ""

    with db_session() as s:
        stmt = (
            select(Attendance, Student.name, Student.class_id, SchoolClass.name)
            .join(Student, Student.id == Attendance.student_id)
            .outerjoin(SchoolClass, SchoolClass.id == Student.class_id)
        )
        if user["role"] == "teacher":
            class_ids = get_teacher_class_ids(s, user["id"])
            if not class_ids:
                return jsonify({"ok": True, "data": []})
            stmt = stmt.where(Student.class_id.in_(class_ids))
        elif user["role"] == "student":
            sid = get_student_id_by_user(s, user["id"])
            stmt = stmt.where(Attendance.student_id == sid)
        if class_id:
            try:
                stmt = stmt.where(Student.class_id == int(class_id))
            except ValueError:
                pass
        if att_date:
            try:
                stmt = stmt.where(Attendance.att_date == date.fromisoformat(att_date))
            except ValueError:
                pass
        rows = s.execute(stmt.order_by(Attendance.att_date.desc(), Attendance.id)).all()
        data = [
            {
                "id": a.id,
                "student_id": a.student_id,
                "student_name": sname,
                "class_id": cid,
                "class_name": cname,
                "att_date": dstr(a.att_date),
                "status": a.status,
                "remark": a.remark or "",
            }
            for a, sname, cid, cname in rows
        ]
    return jsonify({"ok": True, "data": data})


@app.route("/api/attendance/batch", methods=["POST"])
@role_required("admin", "teacher")
def batch_attendance():
    data = request.get_json(silent=True) or {}
    try:
        class_id = int(data.get("class_id"))
        att_date = date.fromisoformat(str(data.get("att_date")))
        records = data.get("records") or []
    except (TypeError, ValueError):
        return error_response("班级或日期格式不正确")
    if not isinstance(records, list):
        return error_response("考勤记录格式不正确")

    user = current_user()
    with db_session() as s:
        if user["role"] == "teacher" and class_id not in get_teacher_class_ids(s, user["id"]):
            return error_response("只能录入自己班级的考勤", 403)
        for rec in records:
            try:
                sid = int(rec.get("student_id"))
                status = str(rec.get("status", "present"))
                remark = str(rec.get("remark", ""))[:100]
            except (TypeError, ValueError):
                continue
            if status not in VALID_ATT_STATUS:
                continue
            existing = s.scalar(
                select(Attendance).where(
                    Attendance.student_id == sid,
                    Attendance.att_date == att_date,
                )
            )
            if existing:
                existing.status = status
                existing.remark = remark
            else:
                s.add(Attendance(student_id=sid, att_date=att_date, status=status, remark=remark))
        log_action(s, user["id"], "录入考勤", f"class={class_id},date={att_date}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ 请假审批

@app.route("/api/leave-requests", methods=["GET"])
@login_required
def list_leave_requests():
    user = current_user()
    with db_session() as s:
        stmt = (
            select(LeaveRequest, Student.name, Student.class_id, SchoolClass.name, User.real_name)
            .join(Student, Student.id == LeaveRequest.student_id)
            .outerjoin(SchoolClass, SchoolClass.id == Student.class_id)
            .outerjoin(User, User.id == LeaveRequest.reviewer_id)
        )
        if user["role"] == "teacher":
            class_ids = get_teacher_class_ids(s, user["id"])
            if not class_ids:
                return jsonify({"ok": True, "data": []})
            stmt = stmt.where(Student.class_id.in_(class_ids))
        elif user["role"] == "student":
            sid = get_student_id_by_user(s, user["id"])
            stmt = stmt.where(LeaveRequest.student_id == sid)
        rows = s.execute(stmt.order_by(LeaveRequest.id.desc())).all()
        data = [
            {
                "id": lr.id,
                "student_id": lr.student_id,
                "student_name": sname,
                "class_id": cid,
                "class_name": cname,
                "reason": lr.reason,
                "start_date": dstr(lr.start_date),
                "end_date": dstr(lr.end_date),
                "status": lr.status,
                "reviewer_id": lr.reviewer_id,
                "reviewer_name": rname,
                "review_note": lr.review_note or "",
                "created_at": dstr(lr.created_at),
                "reviewed_at": dstr(lr.reviewed_at),
            }
            for lr, sname, cid, cname, rname in rows
        ]
    return jsonify({"ok": True, "data": data})


@app.route("/api/leave-requests", methods=["POST"])
@role_required("student")
def create_leave_request():
    data = request.get_json(silent=True)
    cleaned, err = validate_leave(data)
    if err:
        return error_response(err)
    user = current_user()
    with db_session() as s:
        sid = get_student_id_by_user(s, user["id"])
        if sid is None:
            return error_response("未找到对应的学生档案", 404)
        s.add(
            LeaveRequest(
                student_id=sid,
                reason=cleaned["reason"],
                start_date=cleaned["start_date"],
                end_date=cleaned["end_date"],
                status="pending",
            )
        )
    return jsonify({"ok": True}), 201


@app.route("/api/leave-requests/<int:lid>/review", methods=["PUT"])
@role_required("admin", "teacher")
def review_leave_request(lid):
    data = request.get_json(silent=True) or {}
    status = str(data.get("status", "")).strip()
    note = str(data.get("review_note", ""))[:200]
    if status not in VALID_LEAVE_STATUS:
        return error_response("审批状态不正确")
    user = current_user()
    with db_session() as s:
        lr = s.get(LeaveRequest, lid)
        if lr is None:
            return error_response("请假申请不存在", 404)
        if user["role"] == "teacher":
            st = s.get(Student, lr.student_id)
            if st is None or st.class_id not in get_teacher_class_ids(s, user["id"]):
                return error_response("没有权限审批该申请", 403)
        lr.status = status
        lr.reviewer_id = user["id"]
        lr.review_note = note
        lr.reviewed_at = datetime.now()
        log_action(s, user["id"], "审批请假", f"leave={lid},status={status}")
    return jsonify({"ok": True})


# ------------------------------------------------------------------ 操作日志

@app.route("/api/audit-logs")
@role_required("admin")
def list_audit_logs():
    with db_session() as s:
        rows = s.execute(
            select(AuditLog, User.real_name)
            .outerjoin(User, User.id == AuditLog.user_id)
            .order_by(AuditLog.id.desc())
            .limit(500)
        ).all()
        data = [
            {
                "id": log.id,
                "user_id": log.user_id,
                "user_name": uname or "系统",
                "action": log.action,
                "detail": log.detail or "",
                "created_at": dstr(log.created_at),
            }
            for log, uname in rows
        ]
    return jsonify({"ok": True, "data": data})


# ------------------------------------------------------------------ 学生自助

@app.route("/api/profile", methods=["GET"])
@role_required("student")
def get_profile():
    user = current_user()
    with db_session() as s:
        st = s.scalar(select(Student).where(Student.user_id == user["id"]))
        if st is None:
            return error_response("未找到学生档案", 404)
        cname = None
        if st.class_id:
            c = s.get(SchoolClass, st.class_id)
            cname = c.name if c else None
        u = s.get(User, user["id"])
        username = u.username if u else ""
        return jsonify({
            "ok": True,
            "data": {
                "id": st.id,
                "name": st.name,
                "gender": st.gender,
                "age": st.age,
                "class_id": st.class_id,
                "class_name": cname,
                "phone": st.phone or "",
                "email": st.email or "",
                "username": username,
            },
        })


@app.route("/api/profile", methods=["PUT"])
@role_required("student")
def update_profile():
    data = request.get_json(silent=True)
    cleaned, err = validate_student(data, partial=True)
    if err:
        return error_response(err)
    # 学生不能通过这里改班级。
    cleaned.pop("class_id", None)
    user = current_user()
    with db_session() as s:
        st = s.scalar(select(Student).where(Student.user_id == user["id"]))
        if st is None:
            return error_response("未找到学生档案", 404)
        for k, v in cleaned.items():
            setattr(st, k, v)
    return jsonify({"ok": True})


@app.route("/api/my-scores")
@role_required("student")
def my_scores():
    user = current_user()
    with db_session() as s:
        sid = get_student_id_by_user(s, user["id"])
        if sid is None:
            return jsonify({"ok": True, "data": []})
        rows = s.execute(
            select(Score, Course.name)
            .join(Course, Course.id == Score.course_id)
            .where(Score.student_id == sid)
            .order_by(Score.id)
        ).all()
        data = [
            {
                "id": sc.id,
                "course_id": sc.course_id,
                "course_name": cname,
                "score": float(sc.score),
                "created_at": dstr(sc.created_at),
            }
            for sc, cname in rows
        ]
    return jsonify({"ok": True, "data": data})


@app.route("/api/my-attendance")
@role_required("student")
def my_attendance():
    user = current_user()
    with db_session() as s:
        sid = get_student_id_by_user(s, user["id"])
        if sid is None:
            return jsonify({"ok": True, "data": []})
        rows = s.scalars(
            select(Attendance)
            .where(Attendance.student_id == sid)
            .order_by(Attendance.att_date.desc())
        ).all()
        data = [
            {
                "id": a.id,
                "att_date": dstr(a.att_date),
                "status": a.status,
                "remark": a.remark or "",
            }
            for a in rows
        ]
    return jsonify({"ok": True, "data": data})


# ------------------------------------------------------------------ 启动

if __name__ == "__main__":
    init_db()
    print("学生管理系统已启动：http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
