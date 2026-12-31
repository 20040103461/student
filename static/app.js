/* 学生管理系统前端逻辑 */
const GENDER_LABEL = { male: "男", female: "女", other: "其他" };
const ROLE_LABEL = { admin: "管理员", teacher: "教师", student: "学生" };
const ATT_LABEL = { present: "出勤", late: "迟到", leave: "请假", absent: "缺勤" };
const LEAVE_LABEL = { pending: "待审批", approved: "已通过", rejected: "已拒绝" };

let currentUser = null;
let currentView = "dashboard";
const cache = { classes: [], courses: [], users: [], students: [] };

const $ = (sel) => document.querySelector(sel);

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let body = null;
  try {
    body = await res.json();
  } catch (e) {
    /* 非 JSON 响应忽略 */
  }
  if (res.status === 401) {
    showAuth();
    throw new Error((body && body.message) || "请先登录");
  }
  if (!res.ok || (body && body.ok === false)) {
    throw new Error((body && body.message) || `请求失败（HTTP ${res.status}）`);
  }
  return body;
}

function escapeHtml(str) {
  return String(str == null ? "" : str).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[c]));
}

function fmtTime(s) {
  return String(s || "").slice(0, 16);
}

function optionHtml(list, selectedValue, valueKey = "id", labelKey = "name", emptyLabel = "请选择") {
  let html = `<option value="">${emptyLabel}</option>`;
  list.forEach((item) => {
    const value = item[valueKey];
    const label = item[labelKey];
    const sel = String(value) === String(selectedValue) ? "selected" : "";
    html += `<option value="${escapeHtml(value)}" ${sel}>${escapeHtml(label)}</option>`;
  });
  return html;
}

function todayStr() {
  const d = new Date();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${m}-${day}`;
}

/* ---------------------------------------------------------------- 弹窗 */
let modalSubmitHandler = null;

function openModal(title, bodyHtml, onSubmit) {
  $("#modalTitle").textContent = title;
  $("#modalBody").innerHTML = bodyHtml;
  $("#modalTip").textContent = "";
  modalSubmitHandler = onSubmit;
  $("#modal").classList.remove("hidden");
}

function closeModal() {
  $("#modal").classList.add("hidden");
  modalSubmitHandler = null;
}

$("#modalForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (!modalSubmitHandler) return;
  const values = Object.fromEntries(new FormData(ev.target).entries());
  $("#modalTip").textContent = "";
  try {
    await modalSubmitHandler(values);
    closeModal();
    await renderCurrentView();
  } catch (e) {
    $("#modalTip").textContent = e.message;
  }
});

$("#cancelBtn").addEventListener("click", closeModal);

/* ---------------------------------------------------------------- 登录 / 注册 */
function showAuth() {
  currentUser = null;
  $("#appView").classList.add("hidden");
  $("#authView").classList.remove("hidden");
}

function showApp() {
  $("#authView").classList.add("hidden");
  $("#appView").classList.remove("hidden");
  $("#userName").textContent = currentUser.real_name;
  $("#userRole").textContent = ROLE_LABEL[currentUser.role] || currentUser.role;
  renderNav();
  currentView = currentUser.role === "student" ? "profile" : "dashboard";
  renderCurrentView();
}

function renderNav() {
  const role = currentUser.role;
  document.querySelectorAll(".sidebar button[data-view]").forEach((btn) => {
    const roles = (btn.dataset.roles || "").split(",");
    const allowed = roles.includes(role);
    btn.classList.toggle("hidden", !allowed);
  });
}

function setAuthTab(tab) {
  const isLogin = tab === "login";
  $("#tabLogin").classList.toggle("active", isLogin);
  $("#tabRegister").classList.toggle("active", !isLogin);
  $("#loginForm").classList.toggle("hidden", !isLogin);
  $("#registerForm").classList.toggle("hidden", isLogin);
}

$("#tabLogin").addEventListener("click", () => setAuthTab("login"));
$("#tabRegister").addEventListener("click", () => setAuthTab("register"));

$("#loginForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("#loginTip").textContent = "";
  try {
    const res = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        username: $("#loginUsername").value.trim(),
        password: $("#loginPassword").value,
      }),
    });
    currentUser = res.data;
    $("#loginForm").reset();
    showApp();
  } catch (e) {
    $("#loginTip").textContent = e.message;
  }
});

$("#registerForm").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  $("#regTip").textContent = "";
  const username = $("#regUsername").value.trim();
  const realName = $("#regRealName").value.trim();
  const password = $("#regPassword").value;
  const role = document.querySelector('input[name="regRole"]:checked').value;
  if (password !== $("#regPassword2").value) {
    $("#regTip").textContent = "两次输入的密码不一致";
    return;
  }
  try {
    await api("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ username, real_name: realName, password, role }),
    });
    const login = await api("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    currentUser = login.data;
    $("#registerForm").reset();
    showApp();
  } catch (e) {
    $("#regTip").textContent = e.message;
  }
});

$("#logoutBtn").addEventListener("click", async () => {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch (e) {
    /* 忽略 */
  }
  showAuth();
});

$("#passwordBtn").addEventListener("click", () => {
  openModal("修改密码", `
    <label>旧密码 *<input type="password" name="old_password" required></label>
    <label>新密码 *<input type="password" name="new_password" minlength="6" required></label>
    <label>确认新密码 *<input type="password" name="new_password2" minlength="6" required></label>
  `, async (values) => {
    if (values.new_password !== values.new_password2) {
      throw new Error("两次输入的新密码不一致");
    }
    await api("/api/auth/password", {
      method: "PUT",
      body: JSON.stringify({
        old_password: values.old_password,
        new_password: values.new_password,
      }),
    });
  });
});

/* ---------------------------------------------------------------- 导航 */
document.querySelectorAll(".sidebar button[data-view]").forEach((btn) => {
  btn.addEventListener("click", () => {
    currentView = btn.dataset.view;
    renderCurrentView();
  });
});

function setActiveNav() {
  document.querySelectorAll(".sidebar button[data-view]").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === currentView);
  });
}

async function renderCurrentView() {
  setActiveNav();
  const renderers = {
    dashboard: renderDashboard,
    announcements: renderAnnouncements,
    students: renderStudents,
    classes: renderClasses,
    courses: renderCourses,
    scores: renderScores,
    attendance: renderAttendance,
    users: renderUsers,
    profile: renderProfile,
    myScores: renderMyScores,
    myAttendance: renderMyAttendance,
    leaveRequests: renderLeaveRequests,
    auditLogs: renderAuditLogs,
  };
  if (renderers[currentView]) {
    try {
      await renderers[currentView]();
    } catch (e) {
      $("#main").innerHTML = `<div class="panel"><h2>出错了</h2><p class="error">${escapeHtml(e.message)}</p></div>`;
    }
  }
}

/* ---------------------------------------------------------------- 数据加载 */
async function loadClasses() {
  const res = await api("/api/classes");
  cache.classes = res.data || [];
  return cache.classes;
}

async function loadCourses() {
  const res = await api("/api/courses");
  cache.courses = res.data || [];
  return cache.courses;
}

async function loadStudents() {
  const res = await api("/api/students");
  cache.students = res.data || [];
  return cache.students;
}

async function loadTeachers() {
  if (currentUser.role === "admin") {
    const res = await api("/api/users");
    cache.users = res.data || [];
    return cache.users.filter((u) => u.role === "teacher");
  }
  return [];
}

/* ---------------------------------------------------------------- 仪表盘 */
async function renderDashboard() {
  const res = await api("/api/dashboard");
  const d = res.data || {};
  const cards = [];
  const push = (label, num) => cards.push({ label, num });

  if (currentUser.role === "admin") {
    push("学生总数", d.student_count || 0);
    push("班级数", d.class_count || 0);
    push("课程数", d.course_count || 0);
    push("教师数", d.teacher_count || 0);
    push("成绩记录", d.score_count || 0);
    push("公告数", d.announcement_count || 0);
    push("今日考勤", d.today_attendance_count || 0);
    push("待审批请假", d.pending_leave_count || 0);
  } else if (currentUser.role === "teacher") {
    push("我的班级", d.class_count || 0);
    push("本班学生", d.student_count || 0);
    push("我的课程", d.course_count || 0);
    push("成绩记录", d.score_count || 0);
    push("公告数", d.announcement_count || 0);
    push("待审批请假", d.pending_leave_count || 0);
  } else {
    push("成绩记录", d.score_count || 0);
    push("平均分", d.avg_score || 0);
    push("考勤记录", d.attendance_count || 0);
    push("公告数", d.announcement_count || 0);
    push("待审批请假", d.pending_leave_count || 0);
  }

  $("#main").innerHTML = `
    <div class="panel">
      <h2>仪表盘</h2>
      <p class="hint">欢迎，${escapeHtml(currentUser.real_name)}（${ROLE_LABEL[currentUser.role] || currentUser.role}）</p>
      <div class="stat-grid">
        ${cards.map((c) => `<div class="stat-card"><div class="num">${escapeHtml(c.num)}</div><div class="label">${escapeHtml(c.label)}</div></div>`).join("")}
      </div>
    </div>`;
}

/* ---------------------------------------------------------------- 公告 */
async function renderAnnouncements() {
  const res = await api("/api/announcements");
  const list = res.data || [];
  const canPublish = currentUser.role === "admin" || currentUser.role === "teacher";
  $("#main").innerHTML = `
    <div class="panel">
      <h2>公告</h2>
      ${canPublish ? '<div class="toolbar"><button id="annAddBtn" class="primary">发布公告</button></div>' : ""}
      <div id="annList"></div>
    </div>`;

  const box = $("#annList");
  if (!list.length) {
    box.innerHTML = '<p class="muted">暂无公告</p>';
  } else {
    box.innerHTML = list.map((a) => `
      <div class="announcement-item">
        <h3>${escapeHtml(a.title)}</h3>
        <div class="announcement-meta">${escapeHtml(a.author_name || "系统")} · ${fmtTime(a.created_at)}</div>
        <div class="announcement-content">${escapeHtml(a.content)}</div>
        ${(canPublish && (currentUser.role === "admin" || a.author_id === currentUser.id))
          ? `<button class="small danger" onclick="removeAnnouncement(${a.id})">删除</button>` : ""}
      </div>`).join("");
  }

  const addBtn = $("#annAddBtn");
  if (addBtn) {
    addBtn.addEventListener("click", () => {
      openModal("发布公告", `
        <label>标题 *<input type="text" name="title" maxlength="100" required></label>
        <label>内容 *<textarea name="content" rows="5" required></textarea></label>
      `, async (values) => {
        await api("/api/announcements", {
          method: "POST",
          body: JSON.stringify({ title: values.title, content: values.content }),
        });
      });
    });
  }
}

async function removeAnnouncement(id) {
  if (!confirm("确定删除该公告吗？")) return;
  try {
    await api(`/api/announcements/${id}`, { method: "DELETE" });
    await renderCurrentView();
  } catch (e) {
    alert("删除失败：" + e.message);
  }
}

/* ---------------------------------------------------------------- 学生 */
async function renderStudents() {
  await Promise.all([loadClasses(), loadStudents()]);
  $("#main").innerHTML = `
    <div class="panel">
      <h2>学生管理</h2>
      <div class="toolbar">
        <input type="text" id="stuKeyword" placeholder="按姓名 / 班级 / 电话 / 邮箱搜索">
        <select id="stuClassFilter">${optionHtml(cache.classes, "", "id", "name", "全部班级")}</select>
        <button id="stuSearchBtn" class="primary">搜索</button>
        <button id="stuResetBtn">重置</button>
        <button id="stuAddBtn" class="primary">新增学生</button>
        <button id="stuExportBtn">导出 CSV</button>
      </div>
      <table>
        <thead><tr>
          <th>ID</th><th>姓名</th><th>性别</th><th>年龄</th>
          <th>班级</th><th>电话</th><th>邮箱</th><th>操作</th>
        </tr></thead>
        <tbody id="stuTbody"></tbody>
      </table>
    </div>`;

  const load = async () => {
    const keyword = $("#stuKeyword").value.trim();
    const classId = $("#stuClassFilter").value;
    const params = new URLSearchParams();
    if (keyword) params.set("keyword", keyword);
    if (classId) params.set("class_id", classId);
    const qs = params.toString();
    const res = await api("/api/students" + (qs ? `?${qs}` : ""));
    renderStudentRows(res.data || []);
  };

  $("#stuSearchBtn").addEventListener("click", load);
  $("#stuKeyword").addEventListener("keyup", (e) => { if (e.key === "Enter") load(); });
  $("#stuClassFilter").addEventListener("change", load);
  $("#stuResetBtn").addEventListener("click", () => {
    $("#stuKeyword").value = "";
    $("#stuClassFilter").value = "";
    load();
  });
  $("#stuAddBtn").addEventListener("click", () => openStudentModal(null));
  $("#stuExportBtn").addEventListener("click", () => {
    const params = new URLSearchParams();
    const keyword = $("#stuKeyword").value.trim();
    const classId = $("#stuClassFilter").value;
    if (keyword) params.set("keyword", keyword);
    if (classId) params.set("class_id", classId);
    const qs = params.toString();
    window.open(`/api/students/export${qs ? `?${qs}` : ""}`, "_blank");
  });
  await load();
}

function renderStudentRows(rows) {
  const tbody = $("#stuTbody");
  tbody.innerHTML = "";
  if (!rows.length) {
    tbody.innerHTML = '<tr><td colspan="8">暂无数据</td></tr>';
    return;
  }
  rows.forEach((s) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${s.id}</td>
      <td>${escapeHtml(s.name)}</td>
      <td>${GENDER_LABEL[s.gender] || escapeHtml(s.gender)}</td>
      <td>${s.age}</td>
      <td>${escapeHtml(s.class_name || "未分班")}</td>
      <td>${escapeHtml(s.phone || "")}</td>
      <td>${escapeHtml(s.email || "")}</td>
      <td>
        <button class="small" onclick="editStudent(${s.id})">编辑</button>
        <button class="small danger" onclick="removeStudent(${s.id})">删除</button>
      </td>`;
    tbody.appendChild(tr);
  });
}

function openStudentModal(student) {
  const classOptions = optionHtml(cache.classes, student ? student.class_id : "", "id", "name", "未分班");
  openModal(
    student ? "编辑学生" : "新增学生",
    `
      <input type="hidden" name="id" value="${student ? student.id : ""}">
      <label>姓名 *<input type="text" name="name" value="${escapeHtml(student ? student.name : "")}" required></label>
      <label>性别
        <select name="gender">
          <option value="male" ${student && student.gender === "male" ? "selected" : ""}>男</option>
          <option value="female" ${student && student.gender === "female" ? "selected" : ""}>女</option>
          <option value="other" ${student && student.gender === "other" ? "selected" : ""}>其他</option>
        </select>
      </label>
      <label>年龄 *<input type="number" name="age" min="1" max="150" value="${student ? student.age : ""}" required></label>
      <label>班级
        <select name="class_id">${classOptions}</select>
      </label>
      <label>电话<input type="text" name="phone" value="${escapeHtml(student ? student.phone : "")}"></label>
      <label>邮箱<input type="email" name="email" value="${escapeHtml(student ? student.email : "")}"></label>
    `,
    async (values) => {
      const payload = {
        name: values.name,
        gender: values.gender,
        age: parseInt(values.age, 10),
        class_id: values.class_id || null,
        phone: values.phone || "",
        email: values.email || "",
      };
      if (values.id) {
        await api(`/api/students/${values.id}`, { method: "PUT", body: JSON.stringify(payload) });
      } else {
        await api("/api/students", { method: "POST", body: JSON.stringify(payload) });
      }
    }
  );
}

async function editStudent(id) {
  try {
    const res = await api(`/api/students/${id}`);
    openStudentModal(res.data);
  } catch (e) {
    alert("获取学生失败：" + e.message);
  }
}

async function removeStudent(id) {
  if (!confirm("确定删除该学生吗？相关成绩和考勤也会被删除。")) return;
  try {
    await api(`/api/students/${id}`, { method: "DELETE" });
    await renderCurrentView();
  } catch (e) {
    alert("删除失败：" + e.message);
  }
}

/* ---------------------------------------------------------------- 班级 */
async function renderClasses() {
  const classes = await loadClasses();
  const teachers = await loadTeachers();
  const isAdmin = currentUser.role === "admin";
  $("#main").innerHTML = `
    <div class="panel">
      <h2>班级管理</h2>
      <div class="toolbar">
        <button id="classAddBtn" class="primary ${isAdmin ? "" : "hidden"}">新增班级</button>
      </div>
      <table>
        <thead><tr><th>ID</th><th>班级名称</th><th>班主任</th><th>操作</th></tr></thead>
        <tbody id="classTbody"></tbody>
      </table>
    </div>`;

  const tbody = $("#classTbody");
  tbody.innerHTML = "";
  if (!classes.length) {
    tbody.innerHTML = '<tr><td colspan="4">暂无数据</td></tr>';
  }
  classes.forEach((c) => {
    const tr = document.createElement("tr");
    const actions = isAdmin
      ? `<button class="small" onclick="editClass(${c.id})">编辑</button>
         <button class="small danger" onclick="removeClass(${c.id})">删除</button>`
      : "";
    tr.innerHTML = `
      <td>${c.id}</td>
      <td>${escapeHtml(c.name)}</td>
      <td>${escapeHtml(c.head_teacher_name || "未指定")}</td>
      <td>${actions}</td>`;
    tbody.appendChild(tr);
  });

  const addBtn = $("#classAddBtn");
  if (addBtn) {
    addBtn.addEventListener("click", () => openClassModal(null, teachers));
  }
}

function openClassModal(cls, teachers) {
  openModal(
    cls ? "编辑班级" : "新增班级",
    `
      <input type="hidden" name="id" value="${cls ? cls.id : ""}">
      <label>班级名称 *<input type="text" name="name" value="${escapeHtml(cls ? cls.name : "")}" required></label>
      <label>班主任
        <select name="head_teacher_id">
          ${optionHtml(teachers, cls ? cls.head_teacher_id : "", "id", "real_name", "未指定")}
        </select>
      </label>
    `,
    async (values) => {
      const payload = {
        name: values.name,
        head_teacher_id: values.head_teacher_id || null,
      };
      if (values.id) {
        await api(`/api/classes/${values.id}`, { method: "PUT", body: JSON.stringify(payload) });
      } else {
        await api("/api/classes", { method: "POST", body: JSON.stringify(payload) });
      }
    }
  );
}

async function editClass(id) {
  const cls = cache.classes.find((c) => c.id === id);
  const teachers = await loadTeachers();
  openClassModal(cls, teachers);
}

async function removeClass(id) {
  if (!confirm("确定删除该班级吗？该班学生将变为未分班。")) return;
  try {
    await api(`/api/classes/${id}`, { method: "DELETE" });
    await renderCurrentView();
  } catch (e) {
    alert("删除失败：" + e.message);
  }
}

/* ---------------------------------------------------------------- 课程 */
async function renderCourses() {
  const courses = await loadCourses();
  const teachers = await loadTeachers();
  const isAdmin = currentUser.role === "admin";
  $("#main").innerHTML = `
    <div class="panel">
      <h2>课程管理</h2>
      <div class="toolbar">
        <button id="courseAddBtn" class="primary">新增课程</button>
      </div>
      <table>
        <thead><tr><th>ID</th><th>课程名称</th><th>授课教师</th><th>操作</th></tr></thead>
        <tbody id="courseTbody"></tbody>
      </table>
    </div>`;

  const tbody = $("#courseTbody");
  tbody.innerHTML = "";
  if (!courses.length) {
    tbody.innerHTML = '<tr><td colspan="4">暂无数据</td></tr>';
  }
  courses.forEach((c) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${c.id}</td>
      <td>${escapeHtml(c.name)}</td>
      <td>${escapeHtml(c.teacher_name || "未指定")}</td>
      <td>
        <button class="small" onclick="editCourse(${c.id})">编辑</button>
        <button class="small danger" onclick="removeCourse(${c.id})">删除</button>
      </td>`;
    tbody.appendChild(tr);
  });

  $("#courseAddBtn").addEventListener("click", () => openCourseModal(null, teachers, isAdmin));
}

function openCourseModal(course, teachers, isAdmin) {
  const teacherSelect = isAdmin
    ? `<label>授课教师
         <select name="teacher_id">
           ${optionHtml(teachers, course ? course.teacher_id : "", "id", "real_name", "未指定")}
         </select>
       </label>`
    : "";
  openModal(
    course ? "编辑课程" : "新增课程",
    `
      <input type="hidden" name="id" value="${course ? course.id : ""}">
      <label>课程名称 *<input type="text" name="name" value="${escapeHtml(course ? course.name : "")}" required></label>
      ${teacherSelect}
    `,
    async (values) => {
      const payload = {
        name: values.name,
        teacher_id: values.teacher_id || null,
      };
      if (values.id) {
        await api(`/api/courses/${values.id}`, { method: "PUT", body: JSON.stringify(payload) });
      } else {
        await api("/api/courses", { method: "POST", body: JSON.stringify(payload) });
      }
    }
  );
}

async function editCourse(id) {
  const course = cache.courses.find((c) => c.id === id);
  const teachers = await loadTeachers();
  openCourseModal(course, teachers, currentUser.role === "admin");
}

async function removeCourse(id) {
  if (!confirm("确定删除该课程吗？相关成绩也会被删除。")) return;
  try {
    await api(`/api/courses/${id}`, { method: "DELETE" });
    await renderCurrentView();
  } catch (e) {
    alert("删除失败：" + e.message);
  }
}

/* ---------------------------------------------------------------- 成绩 */
async function renderScores() {
  await Promise.all([loadStudents(), loadCourses(), loadClasses()]);
  $("#main").innerHTML = `
    <div class="panel">
      <h2>成绩管理</h2>
      <div class="toolbar">
        <select id="scoreCourseFilter">${optionHtml(cache.courses, "", "id", "name", "全部课程")}</select>
        <select id="scoreClassFilter">${optionHtml(cache.classes, "", "id", "name", "全部班级")}</select>
        <button id="scoreSearchBtn" class="primary">筛选</button>
        <button id="scoreResetBtn">重置</button>
        <button id="scoreAddBtn" class="primary">录入成绩</button>
        <button id="scoreExportBtn">导出 CSV</button>
      </div>
      <div id="scoreStats"></div>
      <p id="scoreSummary" class="hint"></p>
      <table>
        <thead><tr>
          <th>ID</th><th>学生</th><th>班级</th><th>课程</th><th>成绩</th><th>操作</th>
        </tr></thead>
        <tbody id="scoreTbody"></tbody>
      </table>
    </div>`;

  const load = async () => {
    const courseId = $("#scoreCourseFilter").value;
    const classId = $("#scoreClassFilter").value;
    const res = await api("/api/scores" + (courseId ? `?course_id=${courseId}` : ""));
    let rows = res.data || [];
    if (classId) {
      const ids = new Set(
        cache.students.filter((s) => String(s.class_id) === String(classId)).map((s) => s.id)
      );
      rows = rows.filter((r) => ids.has(r.student_id));
    }
    renderScoreRows(rows);
    await loadScoreStats(courseId);
  };

  $("#scoreSearchBtn").addEventListener("click", load);
  $("#scoreResetBtn").addEventListener("click", () => {
    $("#scoreCourseFilter").value = "";
    $("#scoreClassFilter").value = "";
    load();
  });
  $("#scoreAddBtn").addEventListener("click", () => openScoreModal(null));
  $("#scoreExportBtn").addEventListener("click", () => {
    const courseId = $("#scoreCourseFilter").value;
    window.open(`/api/scores/export${courseId ? `?course_id=${courseId}` : ""}`, "_blank");
  });
  await load();
}

async function loadScoreStats(courseId) {
  const res = await api("/api/scores/stats" + (courseId ? `?course_id=${courseId}` : ""));
  $("#scoreStats").innerHTML = renderScoreChart(res.data || {});
}

function renderScoreChart(s) {
  if (!s || !s.total) {
    return '<p class="muted">暂无成绩统计数据</p>';
  }
  const buckets = [
    { label: "0-59 不及格", value: s.b1 || 0, color: "#d33" },
    { label: "60-69 及格", value: s.b2 || 0, color: "#d48806" },
    { label: "70-79 中等", value: s.b3 || 0, color: "#2b7de9" },
    { label: "80-89 良好", value: s.b4 || 0, color: "#2e8b57" },
    { label: "90-100 优秀", value: s.b5 || 0, color: "#1f9d55" },
  ];
  const max = Math.max(...buckets.map((b) => b.value), 1);
  const bars = buckets.map((b) => `
    <div class="chart-row">
      <div class="chart-label">${b.label}</div>
      <div class="chart-bar-track"><div class="chart-bar" style="width:${(b.value / max * 100).toFixed(1)}%;background:${b.color}"></div></div>
      <div class="chart-value">${b.value} 人</div>
    </div>`).join("");
  return `
    <div class="chart-box">
      <h3>成绩分布</h3>
      <p class="hint">共 ${s.total} 人 · 平均 ${s.avg_score} · 最高 ${s.max_score} · 最低 ${s.min_score} · 及格率 ${s.pass_rate}%</p>
      ${bars}
    </div>`;
}

function renderScoreRows(rows) {
  const tbody = $("#scoreTbody");
  tbody.innerHTML = "";
  const summary = $("#scoreSummary");
  if (!rows.length) {
    tbody.innerHTML = '<tr><td colspan="6">暂无数据</td></tr>';
    summary.textContent = "";
    return;
  }
  const nums = rows.map((r) => Number(r.score));
  const total = nums.length;
  const sum = nums.reduce((a, b) => a + b, 0);
  const max = Math.max(...nums);
  const min = Math.min(...nums);
  const pass = nums.filter((n) => n >= 60).length;
  summary.textContent = `共 ${total} 条 · 平均 ${(sum / total).toFixed(1)} 分 · 最高 ${max} · 最低 ${min} · 及格 ${pass} 人`;

  rows.forEach((r) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.id}</td>
      <td>${escapeHtml(r.student_name)}</td>
      <td>${escapeHtml(r.class_name || "未分班")}</td>
      <td>${escapeHtml(r.course_name)}</td>
      <td>${r.score}</td>
      <td>
        <button class="small" onclick="editScore(${r.id})">改分</button>
        <button class="small danger" onclick="removeScore(${r.id})">删除</button>
      </td>`;
    tbody.appendChild(tr);
  });
}

function openScoreModal(score) {
  const studentOptions = optionHtml(cache.students, score ? score.student_id : "", "id", "name", "请选择学生");
  const courseOptions = optionHtml(cache.courses, score ? score.course_id : "", "id", "name", "请选择课程");
  openModal(
    score ? "修改成绩" : "录入成绩",
    `
      <input type="hidden" name="id" value="${score ? score.id : ""}">
      <label>学生
        <select name="student_id" ${score ? "disabled" : ""}>${studentOptions}</select>
      </label>
      <label>课程
        <select name="course_id" ${score ? "disabled" : ""}>${courseOptions}</select>
      </label>
      <label>成绩 *<input type="number" name="score" min="0" max="100" step="0.1" value="${score ? score.score : ""}" required></label>
    `,
    async (values) => {
      if (values.id) {
        await api(`/api/scores/${values.id}`, {
          method: "PUT",
          body: JSON.stringify({ score: parseFloat(values.score) }),
        });
      } else {
        await api("/api/scores", {
          method: "POST",
          body: JSON.stringify({
            student_id: parseInt(values.student_id, 10),
            course_id: parseInt(values.course_id, 10),
            score: parseFloat(values.score),
          }),
        });
      }
    }
  );
}

async function editScore(id) {
  const res = await api("/api/scores");
  const score = (res.data || []).find((s) => s.id === id);
  if (!score) {
    alert("未找到该成绩记录");
    return;
  }
  openScoreModal(score);
}

async function removeScore(id) {
  if (!confirm("确定删除该成绩记录吗？")) return;
  try {
    await api(`/api/scores/${id}`, { method: "DELETE" });
    await renderCurrentView();
  } catch (e) {
    alert("删除失败：" + e.message);
  }
}

/* ---------------------------------------------------------------- 考勤 */
async function renderAttendance() {
  await Promise.all([loadClasses(), loadStudents()]);
  $("#main").innerHTML = `
    <div class="panel">
      <h2>考勤管理</h2>
      <div class="toolbar">
        <select id="attClassFilter">${optionHtml(cache.classes, "", "id", "name", "请选择班级")}</select>
        <input type="date" id="attDate" value="${todayStr()}">
        <button id="attLoadBtn" class="primary">加载</button>
        <button id="attSaveBtn" class="primary">保存考勤</button>
      </div>
      <p id="attSummary" class="hint"></p>
      <table>
        <thead><tr><th>ID</th><th>姓名</th><th>班级</th><th>考勤状态</th><th>备注</th></tr></thead>
        <tbody id="attTbody"></tbody>
      </table>
    </div>`;

  const load = async () => {
    const classId = $("#attClassFilter").value;
    const dateVal = $("#attDate").value;
    const tbody = $("#attTbody");
    if (!classId || !dateVal) {
      tbody.innerHTML = '<tr><td colspan="5">请选择班级和日期</td></tr>';
      $("#attSummary").textContent = "";
      return;
    }
    const students = cache.students.filter((s) => String(s.class_id) === String(classId));
    const res = await api(`/api/attendance?class_id=${classId}&date=${dateVal}`);
    const existing = {};
    (res.data || []).forEach((a) => { existing[a.student_id] = a; });
    tbody.innerHTML = "";
    if (!students.length) {
      tbody.innerHTML = '<tr><td colspan="5">该班级暂无学生</td></tr>';
      $("#attSummary").textContent = "";
      return;
    }
    students.forEach((s) => {
      const rec = existing[s.id] || {};
      const mk = (val) => `<option value="${val}" ${(rec.status || "present") === val ? "selected" : ""}>${ATT_LABEL[val]}</option>`;
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${s.id}</td>
        <td>${escapeHtml(s.name)}</td>
        <td>${escapeHtml(s.class_name || "未分班")}</td>
        <td><select class="att-status" data-sid="${s.id}" data-field="status">
          ${mk("present")}${mk("late")}${mk("leave")}${mk("absent")}
        </select></td>
        <td><input type="text" class="att-remark" data-sid="${s.id}" data-field="remark" value="${escapeHtml(rec.remark || "")}"></td>`;
      tbody.appendChild(tr);
    });
    const cls = cache.classes.find((c) => String(c.id) === String(classId));
    $("#attSummary").textContent = `班级：${cls ? cls.name : ""} · 日期：${dateVal} · 共 ${students.length} 名学生`;
  };

  $("#attLoadBtn").addEventListener("click", load);
  $("#attSaveBtn").addEventListener("click", async () => {
    const dateVal = $("#attDate").value;
    const records = [];
    document.querySelectorAll("#attTbody select[data-field=status]").forEach((sel) => {
      const sid = parseInt(sel.dataset.sid, 10);
      const remarkInput = document.querySelector(`#attTbody input[data-sid="${sid}"]`);
      records.push({ student_id: sid, status: sel.value, remark: remarkInput ? remarkInput.value : "" });
    });
    if (!records.length) {
      alert("没有可保存的考勤记录");
      return;
    }
    try {
      await api("/api/attendance/batch", {
        method: "POST",
        body: JSON.stringify({ date: dateVal, records }),
      });
      alert("考勤保存成功");
      await load();
    } catch (e) {
      alert("保存失败：" + e.message);
    }
  });

  await load();
}

/* ---------------------------------------------------------------- 用户管理 */
async function renderUsers() {
  const res = await api("/api/users");
  const users = res.data || [];
  $("#main").innerHTML = `
    <div class="panel">
      <h2>用户管理</h2>
      <div class="toolbar"><button id="userAddBtn" class="primary">新增用户</button></div>
      <table>
        <thead><tr><th>ID</th><th>用户名</th><th>姓名</th><th>角色</th><th>创建时间</th><th>操作</th></tr></thead>
        <tbody id="userTbody"></tbody>
      </table>
    </div>`;

  const tbody = $("#userTbody");
  tbody.innerHTML = "";
  if (!users.length) {
    tbody.innerHTML = '<tr><td colspan="6">暂无数据</td></tr>';
  }
  users.forEach((u) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${u.id}</td>
      <td>${escapeHtml(u.username)}</td>
      <td>${escapeHtml(u.real_name)}</td>
      <td>${ROLE_LABEL[u.role] || u.role}</td>
      <td>${fmtTime(u.created_at)}</td>
      <td>
        <button class="small" onclick="editUser(${u.id})">编辑</button>
        <button class="small danger" onclick="removeUser(${u.id})">删除</button>
      </td>`;
    tbody.appendChild(tr);
  });

  $("#userAddBtn").addEventListener("click", () => openUserModal(null));
}

function openUserModal(u) {
  const roleOptions = ["admin", "teacher", "student"].map((r) =>
    `<option value="${r}" ${u && u.role === r ? "selected" : ""}>${ROLE_LABEL[r]}</option>`
  ).join("");
  openModal(
    u ? "编辑用户" : "新增用户",
    `
      <input type="hidden" name="id" value="${u ? u.id : ""}">
      <label>用户名 *<input type="text" name="username" value="${escapeHtml(u ? u.username : "")}" required></label>
      <label>姓名 *<input type="text" name="real_name" value="${escapeHtml(u ? u.real_name : "")}" required></label>
      <label>密码 ${u ? "" : "*"}<input type="password" name="password" minlength="6" ${u ? 'placeholder="留空则不修改"' : "required"}></label>
      <label>角色<select name="role">${roleOptions}</select></label>
    `,
    async (values) => {
      const payload = {
        username: values.username,
        real_name: values.real_name,
        role: values.role,
      };
      if (values.password) payload.password = values.password;
      if (values.id) {
        await api(`/api/users/${values.id}`, { method: "PUT", body: JSON.stringify(payload) });
      } else {
        await api("/api/users", { method: "POST", body: JSON.stringify(payload) });
      }
    }
  );
}

async function editUser(id) {
  const res = await api("/api/users");
  const u = (res.data || []).find((x) => x.id === id);
  if (!u) {
    alert("未找到该用户");
    return;
  }
  openUserModal(u);
}

async function removeUser(id) {
  if (!confirm("确定删除该用户吗？")) return;
  try {
    await api(`/api/users/${id}`, { method: "DELETE" });
    await renderCurrentView();
  } catch (e) {
    alert("删除失败：" + e.message);
  }
}

/* ---------------------------------------------------------------- 学生自助服务 */
async function renderProfile() {
  const res = await api("/api/profile");
  const p = res.data;
  $("#main").innerHTML = `
    <div class="panel">
      <h2>我的信息</h2>
      <form id="profileForm">
        <div class="form-grid">
          <label>姓名 *<input type="text" name="name" value="${escapeHtml(p.name)}" required></label>
          <label>性别
            <select name="gender">
              <option value="male" ${p.gender === "male" ? "selected" : ""}>男</option>
              <option value="female" ${p.gender === "female" ? "selected" : ""}>女</option>
              <option value="other" ${p.gender === "other" ? "selected" : ""}>其他</option>
            </select>
          </label>
          <label>年龄 *<input type="number" name="age" min="1" max="150" value="${p.age}" required></label>
          <label>电话<input type="text" name="phone" value="${escapeHtml(p.phone || "")}"></label>
          <label>邮箱<input type="email" name="email" value="${escapeHtml(p.email || "")}"></label>
          <label>班级<input type="text" value="${escapeHtml(p.class_name || "未分班")}" disabled></label>
        </div>
        <button type="submit" class="primary">保存</button>
        <p id="profileTip" class="hint"></p>
      </form>
    </div>`;

  $("#profileForm").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    $("#profileTip").textContent = "";
    const values = Object.fromEntries(new FormData(ev.target).entries());
    try {
      await api("/api/profile", {
        method: "PUT",
        body: JSON.stringify({
          name: values.name,
          gender: values.gender,
          age: parseInt(values.age, 10),
          phone: values.phone || "",
          email: values.email || "",
        }),
      });
      $("#profileTip").textContent = "保存成功";
    } catch (e) {
      $("#profileTip").textContent = e.message;
      $("#profileTip").classList.add("error");
    }
  });
}

async function renderMyScores() {
  const res = await api("/api/my-scores");
  const d = res.data || {};
  const items = d.items || [];
  $("#main").innerHTML = `
    <div class="panel">
      <h2>我的成绩</h2>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">${d.avg_score}</div><div class="label">平均分</div></div>
        <div class="stat-card"><div class="num">${d.max_score}</div><div class="label">最高分</div></div>
        <div class="stat-card"><div class="num">${d.min_score}</div><div class="label">最低分</div></div>
      </div>
      <table>
        <thead><tr><th>课程</th><th>成绩</th><th>录入时间</th></tr></thead>
        <tbody id="myScoreTbody"></tbody>
      </table>
    </div>`;

  const tbody = $("#myScoreTbody");
  tbody.innerHTML = "";
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="3">暂无成绩</td></tr>';
  }
  items.forEach((i) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${escapeHtml(i.course_name)}</td><td>${i.score}</td><td>${fmtTime(i.created_at)}</td>`;
    tbody.appendChild(tr);
  });
}

async function renderMyAttendance() {
  const res = await api("/api/my-attendance");
  const d = res.data || {};
  const items = d.items || [];
  const counts = d.counts || {};
  $("#main").innerHTML = `
    <div class="panel">
      <h2>我的考勤</h2>
      <div class="stat-grid">
        <div class="stat-card"><div class="num">${counts.present || 0}</div><div class="label">出勤</div></div>
        <div class="stat-card"><div class="num">${counts.late || 0}</div><div class="label">迟到</div></div>
        <div class="stat-card"><div class="num">${counts.leave || 0}</div><div class="label">请假</div></div>
        <div class="stat-card"><div class="num">${counts.absent || 0}</div><div class="label">缺勤</div></div>
      </div>
      <table>
        <thead><tr><th>日期</th><th>状态</th><th>备注</th></tr></thead>
        <tbody id="myAttTbody"></tbody>
      </table>
    </div>`;

  const tbody = $("#myAttTbody");
  tbody.innerHTML = "";
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="3">暂无考勤记录</td></tr>';
  }
  items.forEach((i) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${escapeHtml(i.att_date)}</td><td class="status-${i.status}">${ATT_LABEL[i.status] || i.status}</td><td>${escapeHtml(i.remark || "")}</td>`;
    tbody.appendChild(tr);
  });
}

/* ---------------------------------------------------------------- 请假审批 */
async function renderLeaveRequests() {
  const isStudent = currentUser.role === "student";
  const res = await api("/api/leave-requests");
  const list = res.data || [];
  $("#main").innerHTML = `
    <div class="panel">
      <h2>${isStudent ? "我的请假" : "请假审批"}</h2>
      ${isStudent ? '<div class="toolbar"><button id="leaveAddBtn" class="primary">申请请假</button></div>' : ""}
      <table>
        <thead><tr>
          <th>ID</th><th>学生</th><th>班级</th><th>事由</th><th>开始</th><th>结束</th>
          <th>状态</th><th>审批人</th><th>审批意见</th><th>操作</th>
        </tr></thead>
        <tbody id="leaveTbody"></tbody>
      </table>
    </div>`;

  const tbody = $("#leaveTbody");
  tbody.innerHTML = "";
  if (!list.length) {
    tbody.innerHTML = '<tr><td colspan="10">暂无请假记录</td></tr>';
  }
  list.forEach((r) => {
    let actions = "";
    if (isStudent && r.status === "pending") {
      actions = `<button class="small danger" onclick="cancelLeave(${r.id})">取消</button>`;
    } else if (!isStudent && r.status === "pending") {
      actions = `<button class="small" onclick="reviewLeave(${r.id}, 'approved')">通过</button>
                 <button class="small danger" onclick="reviewLeave(${r.id}, 'rejected')">拒绝</button>`;
    }
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${r.id}</td>
      <td>${escapeHtml(r.student_name)}</td>
      <td>${escapeHtml(r.class_name || "未分班")}</td>
      <td>${escapeHtml(r.reason)}</td>
      <td>${escapeHtml(r.start_date)}</td>
      <td>${escapeHtml(r.end_date)}</td>
      <td><span class="leave-${r.status}">${LEAVE_LABEL[r.status] || r.status}</span></td>
      <td>${escapeHtml(r.reviewer_name || "")}</td>
      <td>${escapeHtml(r.review_note || "")}</td>
      <td>${actions}</td>`;
    tbody.appendChild(tr);
  });

  const addBtn = $("#leaveAddBtn");
  if (addBtn) {
    addBtn.addEventListener("click", () => {
      openModal("申请请假", `
        <label>事由 *<textarea name="reason" rows="3" maxlength="200" required></textarea></label>
        <label>开始日期 *<input type="date" name="start_date" required></label>
        <label>结束日期 *<input type="date" name="end_date" required></label>
      `, async (values) => {
        await api("/api/leave-requests", {
          method: "POST",
          body: JSON.stringify({
            reason: values.reason,
            start_date: values.start_date,
            end_date: values.end_date,
          }),
        });
      });
    });
  }
}

function reviewLeave(id, status) {
  const label = status === "approved" ? "通过" : "拒绝";
  openModal(`审批${label}`, `
    <label>审批意见<textarea name="review_note" rows="3" maxlength="200"></textarea></label>
  `, async (values) => {
    await api(`/api/leave-requests/${id}/${status}`, {
      method: "POST",
      body: JSON.stringify({ review_note: values.review_note || "" }),
    });
  });
}

async function cancelLeave(id) {
  if (!confirm("确定取消该请假申请吗？")) return;
  try {
    await api(`/api/leave-requests/${id}`, { method: "DELETE" });
    await renderCurrentView();
  } catch (e) {
    alert("取消失败：" + e.message);
  }
}

/* ---------------------------------------------------------------- 操作日志 */
async function renderAuditLogs() {
  const res = await api("/api/audit-logs");
  const list = res.data || [];
  $("#main").innerHTML = `
    <div class="panel">
      <h2>操作日志</h2>
      <table>
        <thead><tr><th>ID</th><th>操作</th><th>详情</th><th>操作人</th><th>时间</th></tr></thead>
        <tbody id="auditTbody"></tbody>
      </table>
    </div>`;

  const tbody = $("#auditTbody");
  tbody.innerHTML = "";
  if (!list.length) {
    tbody.innerHTML = '<tr><td colspan="5">暂无日志</td></tr>';
  }
  list.forEach((l) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${l.id}</td>
      <td>${escapeHtml(l.action)}</td>
      <td>${escapeHtml(l.detail || "")}</td>
      <td>${escapeHtml(l.user_name || "")}</td>
      <td>${fmtTime(l.created_at)}</td>`;
    tbody.appendChild(tr);
  });
}
