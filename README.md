# 学生管理系统

一个前后端分离（由 Flask 统一托管静态页面）的学生管理系统。

## ssss

## 功能

- 用户注册 / 登录 / 退出 / 修改密码
- 三种角色：
  - 管理员（admin）：全部功能，含用户管理、班级/学生/课程/成绩/公告/考勤管理
  - 教师（teacher）：管理本班学生、自己授课的课程和成绩、本班考勤，发布公告
  - 学生（student）：查看/完善个人信息，查看自己的成绩和考勤，查看公告
- 仪表盘：按角色展示统计信息
- 公告管理
- 考勤管理（按班级 + 日期批量录入）
- 学生管理（搜索、筛选）
- 班级管理（班主任）
- 课程管理（授课教师）
- 成绩管理（录入、改分、统计）

## 技术栈

- 后端：Python 3 + Flask + PyMySQL
- 数据库：MySQL（默认库名 `student_db`）
- 前端：原生 HTML / CSS / JavaScript

## 目录结构

```
student-management/
├── app.py            # 后端主程序（含 API 和数据库自动初始化）
├── requirements.txt  # Python 依赖
├── schema.sql        # 数据库建库建表脚本（可选，app.py 会自动执行）
├── static/
│   ├── index.html    # 前端页面
│   ├── style.css     # 样式
│   └── app.js        # 前端逻辑
└── README.md
```

## 快速启动

### 1. 安装依赖

```bash
cd student-management
pip install -r requirements.txt
```

如果 pip 速度慢，可使用国内镜像：

```bash
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
```

### 2. 确认 MySQL 可用

默认使用 `root / 123456` 连接本机 MySQL。如果你的配置不同，可通过环境变量覆盖：

- Windows PowerShell：
  ```powershell
  $env:MYSQL_PASSWORD="你的密码"
  ```
- Linux / macOS：
  ```bash
  export MYSQL_PASSWORD="你的密码"
  ```

### 3. 启动后端

```bash
python app.py
```

程序启动时会自动创建 `student_db` 数据库和所有数据表，并内置默认管理员。

### 4. 打开页面

浏览器访问：<http://127.0.0.1:5000>

## 默认账号

| 用户名 | 密码 | 角色 |
| --- | --- | --- |
| admin | admin123 | 管理员 |

> 登录后请尽快修改默认密码。

## 使用流程

1. 用 `admin / admin123` 登录；
2. 在「用户管理」创建教师账号、学生账号；
3. 在「班级管理」创建班级并指定班主任；
4. 在「课程管理」创建课程并指定授课教师；
5. 在「学生管理」录入学生并分班；
6. 教师登录后录入成绩、考勤；
7. 学生登录后查看个人信息、成绩、考勤。

## API 列表

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | /api/health | 健康检查 |
| POST | /api/auth/register | 注册（教师/学生） |
| POST | /api/auth/login | 登录 |
| POST | /api/auth/logout | 退出 |
| GET | /api/auth/me | 当前登录用户 |
| PUT | /api/auth/password | 修改密码 |
| GET | /api/dashboard | 仪表盘统计 |
| GET/POST | /api/users | 用户列表 / 新增（管理员） |
| PUT/DELETE | /api/users/:id | 更新 / 删除用户（管理员） |
| GET/POST | /api/classes | 班级列表 / 新增 |
| PUT/DELETE | /api/classes/:id | 更新 / 删除班级 |
| GET/POST | /api/students | 学生列表 / 新增 |
| GET/PUT/DELETE | /api/students/:id | 单个学生 / 更新 / 删除 |
| GET/POST | /api/courses | 课程列表 / 新增 |
| PUT/DELETE | /api/courses/:id | 更新 / 删除课程 |
| GET/POST | /api/scores | 成绩列表 / 录入 |
| PUT/DELETE | /api/scores/:id | 改分 / 删除成绩 |
| GET/POST | /api/announcements | 公告列表 / 发布 |
| DELETE | /api/announcements/:id | 删除公告 |
| GET | /api/attendance | 考勤列表 |
| POST | /api/attendance/batch | 批量保存考勤 |
| GET/PUT | /api/profile | 学生个人信息 |
| GET | /api/my-scores | 学生成绩 |
| GET | /api/my-attendance | 学生考勤 |

## 说明

- 数据库账号密码仅作为本地开发默认值，生产环境务必通过环境变量配置，并设置 `SECRET_KEY`、限制数据库访问权限。
- 密码使用哈希存储，不会明文保存。
