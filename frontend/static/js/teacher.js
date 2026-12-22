/* Teacher Dashboard interactive controller */

const teacherState = {
  metadata: { departments: [], semesters: [], subjects: [], teacher: null },
  students: [],
  attendanceSession: null,
  activeReportType: "subject",
  charts: {
    overviewTrend: null,
    overviewSubject: null,
    reportSubject: null,
    reportStudent: null,
    reportMonthly: null,
  },
  pendingDelete: null, // { type: 'student' | 'subject', id: number }
};

let studentFormModalInstance = null;
let subjectFormModalInstance = null;
let deleteConfirmModalInstance = null;

function renderPercentageBadge(pct) {
  const cls = pct >= 75 ? "badge-status-green" : "badge-status-red";
  return `<span class="${cls}">${pct}%</span>`;
}

function destroyChart(key) {
  if (teacherState.charts[key]) {
    teacherState.charts[key].destroy();
    teacherState.charts[key] = null;
  }
}

function switchSection(sectionId) {
  const titles = {
    overviewSection: "Dashboard Overview",
    studentsSection: "Manage Students",
    subjectsSection: "Course Subjects",
    attendanceSection: "Manage Attendance",
    reportsSection: "Attendance Reports",
  };
  document.getElementById("pageHeading").textContent = titles[sectionId] || "Dashboard";

  document.querySelectorAll(".sidebar-link").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.section === sectionId);
  });
  document.querySelectorAll(".dashboard-section").forEach((sec) => {
    sec.classList.toggle("active", sec.id === sectionId);
  });

  if (sectionId === "overviewSection") loadOverview();
  if (sectionId === "studentsSection") loadStudents();
  if (sectionId === "subjectsSection") renderSubjectsTable();
  if (sectionId === "attendanceSection") loadAttendanceSheet();
  if (sectionId === "reportsSection") loadActiveReport();
}

function populateDeptAndSemSelects() {
  const { departments, semesters, subjects } = teacherState.metadata;

  const deptFilterIds = [
    "studentDeptFilter",
    "repSubDept",
    "repDailyDept",
    "repMonthlyDept",
  ];
  deptFilterIds.forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    sel.innerHTML = `<option value="">All Departments</option>` +
      departments.map((d) => `<option value="${escapeHtml(d.code)}">${escapeHtml(d.code)} - ${escapeHtml(d.name)}</option>`).join("");
  });

  const requiredDeptIds = ["attDeptSelect", "stuModalDept", "subModalDept"];
  requiredDeptIds.forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    sel.innerHTML = departments
      .map((d) => `<option value="${escapeHtml(d.code)}">${escapeHtml(d.code)} - ${escapeHtml(d.name)}</option>`)
      .join("");
  });

  const semFilterIds = [
    "studentSemFilter",
    "repSubSem",
    "repDailySem",
    "repMonthlySem",
  ];
  semFilterIds.forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    sel.innerHTML = `<option value="">All Semesters</option>` +
      semesters.map((s) => `<option value="${s}">Semester ${s}</option>`).join("");
  });

  const requiredSemIds = ["attSemSelect", "stuModalSem", "subModalSem"];
  requiredSemIds.forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    sel.innerHTML = semesters.map((s) => `<option value="${s}">Semester ${s}</option>`).join("");
  });

  // Update sidebar badge count for subjects
  const subNavBtn = document.querySelector('.sidebar-link[data-section="subjectsSection"]');
  if (subNavBtn) {
    subNavBtn.innerHTML = `
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>
      </svg>
      Subjects (${subjects.length})
    `;
  }

  document.getElementById("attDeptSelect").value = "CSE";
  document.getElementById("attSemSelect").value = "5";
  updateAttendanceSubjectsDropdown();
  updateReportSubjectFilters();
}

function updateAttendanceSubjectsDropdown() {
  const dept = document.getElementById("attDeptSelect").value;
  const sem = Number(document.getElementById("attSemSelect").value);
  const subSel = document.getElementById("attSubjectSelect");

  const filtered = teacherState.metadata.subjects.filter(
    (s) => s.department === dept && s.semester === sem
  );
  if (filtered.length === 0) {
    subSel.innerHTML = `<option value="">No subjects for ${escapeHtml(dept)} Sem ${sem}</option>`;
  } else {
    subSel.innerHTML = filtered
      .map((s) => `<option value="${s.id}">${escapeHtml(s.code)} - ${escapeHtml(s.name)}</option>`)
      .join("");
  }
}

function updateReportSubjectFilters() {
  const subjectOptions = `<option value="">All Subjects</option>` +
    teacherState.metadata.subjects
      .map((s) => `<option value="${s.id}">${escapeHtml(s.code)} - ${escapeHtml(s.name)}</option>`)
      .join("");
  document.getElementById("repDailySubject").innerHTML = subjectOptions;
  document.getElementById("repMonthlySubject").innerHTML = subjectOptions;
}

async function loadOverview() {
  try {
    const data = await apiRequest("/api/teacher/overview");
    document.getElementById("kpiTotalStudents").textContent = data.total_students;
    document.getElementById("kpiTotalClasses").textContent = data.total_classes_conducted;
    document.getElementById("kpiOverallPct").textContent = `${data.overall_attendance_percentage}%`;
    document.getElementById("kpiPresentToday").textContent = data.present_today;
    document.getElementById("kpiAbsentToday").textContent = data.absent_today;

    renderOverviewCharts(data.daily_trend, data.subject_summary);

    const lowBody = document.getElementById("lowAttendanceTableBody");
    if (!data.low_attendance_students.length) {
      lowBody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">Great news! No students are below 75% attendance.</td></tr>`;
    } else {
      lowBody.innerHTML = data.low_attendance_students
        .map(
          (st) => `
          <tr>
            <td class="fw-semibold text-primary">${escapeHtml(st.usn)}</td>
            <td>${escapeHtml(st.name)} <span class="text-muted small">(${escapeHtml(st.department)} S${st.semester})</span></td>
            <td>${st.present_classes} / ${st.total_classes}</td>
            <td>${renderPercentageBadge(st.percentage)}</td>
            <td class="text-end">
              <button class="btn btn-sm btn-outline-primary" onclick="openStudentReportFromAnywhere(${st.id})">
                Report
              </button>
            </td>
          </tr>
        `
        )
        .join("");
    }

    const recBody = document.getElementById("recentSessionsTableBody");
    if (!data.recent_sessions || !data.recent_sessions.length) {
      recBody.innerHTML = `<tr><td colspan="4" class="text-center text-muted py-4">No attendance sessions recorded yet.</td></tr>`;
    } else {
      recBody.innerHTML = data.recent_sessions
        .map(
          (s) => `
          <tr>
            <td class="small fw-medium">${escapeHtml(s.date)}</td>
            <td><span class="fw-semibold text-primary">${escapeHtml(s.subject_code)}</span> <span class="small text-muted">${escapeHtml(s.subject_name)}</span></td>
            <td><span class="text-success fw-semibold">${s.present}</span> / ${s.total} (${s.percentage}%)</td>
            <td class="text-end">
              <button class="btn btn-sm btn-outline-secondary" onclick="jumpToEditAttendance('${escapeHtml(s.department)}', ${s.semester}, ${s.subject_id}, '${escapeHtml(s.date)}')">
                Edit
              </button>
            </td>
          </tr>
        `
        )
        .join("");
    }
  } catch (err) {
    showToast(err.message, "danger");
  }
}

function jumpToEditAttendance(department, semester, subjectId, dateStr) {
  document.getElementById("attDeptSelect").value = department;
  document.getElementById("attSemSelect").value = String(semester);
  updateAttendanceSubjectsDropdown();
  document.getElementById("attSubjectSelect").value = String(subjectId);
  document.getElementById("attDateInput").value = dateStr;
  switchSection("attendanceSection");
}

function renderOverviewCharts(dailyTrend, subjectSummary) {
  destroyChart("overviewTrend");
  const trendCtx = document.getElementById("overviewTrendChart").getContext("2d");
  teacherState.charts.overviewTrend = new Chart(trendCtx, {
    type: "line",
    data: {
      labels: dailyTrend.map((d) => d.date),
      datasets: [
        {
          label: "Attendance %",
          data: dailyTrend.map((d) => d.percentage),
          borderColor: "#2563eb",
          backgroundColor: "rgba(37, 99, 235, 0.14)",
          fill: true,
          tension: 0.3,
          pointRadius: 4,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: { beginAtZero: true, max: 100, ticks: { callback: (v) => `${v}%` } },
      },
    },
  });

  destroyChart("overviewSubject");
  const subCtx = document.getElementById("overviewSubjectChart").getContext("2d");
  teacherState.charts.overviewSubject = new Chart(subCtx, {
    type: "bar",
    data: {
      labels: subjectSummary.map((s) => s.code),
      datasets: [
        {
          label: "Attendance %",
          data: subjectSummary.map((s) => s.percentage),
          backgroundColor: subjectSummary.map((s) => (s.percentage >= 75 ? "#2563eb" : "#ef4444")),
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: { beginAtZero: true, max: 100, ticks: { callback: (v) => `${v}%` } },
      },
    },
  });
}

/* ---------------- MANAGE STUDENTS ---------------- */

async function loadStudents() {
  const search = document.getElementById("studentSearchInput").value.trim();
  const department = document.getElementById("studentDeptFilter").value;
  const semester = document.getElementById("studentSemFilter").value;

  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (department) params.set("department", department);
  if (semester) params.set("semester", semester);

  try {
    const data = await apiRequest(`/api/teacher/students?${params.toString()}`);
    teacherState.students = data.students;
    renderStudentsTable(data.students);
    populateStudentReportSelector();
  } catch (err) {
    showToast(err.message, "danger");
  }
}

function renderStudentsTable(students) {
  const tbody = document.getElementById("studentsTableBody");
  if (!students.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-4">No students found matching your filters.</td></tr>`;
    return;
  }

  tbody.innerHTML = students
    .map(
      (st) => `
      <tr>
        <td class="fw-semibold text-primary">${escapeHtml(st.usn)}</td>
        <td class="fw-medium">${escapeHtml(st.name)}</td>
        <td class="text-muted small">${escapeHtml(st.email)}</td>
        <td><span class="badge bg-primary-subtle text-primary">${escapeHtml(st.department)}</span></td>
        <td>Sem ${st.semester}</td>
        <td>
          ${st.total_classes > 0
            ? `${renderPercentageBadge(st.attendance_percentage)} <span class="small text-muted ms-1">(${st.present_classes}/${st.total_classes})</span>`
            : `<span class="text-muted small">No classes yet</span>`}
        </td>
        <td class="text-end text-nowrap">
          <button class="btn btn-sm btn-outline-primary me-1" onclick="openStudentReportFromAnywhere(${st.id})">Report</button>
          <button class="btn btn-sm btn-outline-secondary me-1" onclick="openEditStudentModal(${st.id})">Edit</button>
          <button class="btn btn-sm btn-outline-danger" onclick="openDeleteModal('student', ${st.id}, '${escapeHtml(st.name)} (${escapeHtml(st.usn)})')">Delete</button>
        </td>
      </tr>
    `
    )
    .join("");
}

function openAddStudentModal() {
  document.getElementById("studentModalTitle").textContent = "Add New Student";
  document.getElementById("stuModalId").value = "";
  document.getElementById("stuModalName").value = "";
  document.getElementById("stuModalUsn").value = "";
  document.getElementById("stuModalEmail").value = "";
  document.getElementById("stuModalDept").value = "CSE";
  document.getElementById("stuModalSem").value = "5";
  document.getElementById("stuModalPassword").value = "";
  document.getElementById("stuModalPassword").required = true;
  document.getElementById("stuPasswordHint").textContent = "(required, min 6 chars)";
  studentFormModalInstance.show();
}

function openEditStudentModal(studentId) {
  const st = teacherState.students.find((s) => s.id === studentId);
  if (!st) return;

  document.getElementById("studentModalTitle").textContent = "Edit Student Details";
  document.getElementById("stuModalId").value = st.id;
  document.getElementById("stuModalName").value = st.name;
  document.getElementById("stuModalUsn").value = st.usn;
  document.getElementById("stuModalEmail").value = st.email;
  document.getElementById("stuModalDept").value = st.department;
  document.getElementById("stuModalSem").value = String(st.semester);
  document.getElementById("stuModalPassword").value = "";
  document.getElementById("stuModalPassword").required = false;
  document.getElementById("stuPasswordHint").textContent = "(leave blank to keep current password)";
  studentFormModalInstance.show();
}

function openDeleteModal(type, id, label) {
  teacherState.pendingDelete = { type, id };
  document.getElementById("deleteTargetName").textContent = label;
  deleteConfirmModalInstance.show();
}

async function handleStudentFormSubmit(e) {
  e.preventDefault();
  const id = document.getElementById("stuModalId").value;
  const payload = {
    name: document.getElementById("stuModalName").value.trim(),
    usn: document.getElementById("stuModalUsn").value.trim().toUpperCase(),
    email: document.getElementById("stuModalEmail").value.trim().toLowerCase(),
    department: document.getElementById("stuModalDept").value,
    semester: Number(document.getElementById("stuModalSem").value),
    password: document.getElementById("stuModalPassword").value,
  };

  const btn = document.getElementById("stuModalSaveBtn");
  btn.disabled = true;
  try {
    if (id) {
      const res = await apiRequest(`/api/teacher/students/${id}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showToast(res.message, "success");
    } else {
      const res = await apiRequest("/api/teacher/students", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast(res.message, "success");
    }
    studentFormModalInstance.hide();
    await loadStudents();
    loadOverview();
  } catch (err) {
    showToast(err.message, "danger");
  } finally {
    btn.disabled = false;
  }
}

/* ---------------- MANAGE SUBJECTS ---------------- */

function renderSubjectsTable() {
  const subjects = teacherState.metadata.subjects || [];
  document.getElementById("subjectsCountHint").textContent =
    `Showing ${subjects.length} configured subject(s) across departments`;

  const tbody = document.getElementById("subjectsTableBody");
  if (!subjects.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">No subjects found.</td></tr>`;
    return;
  }

  tbody.innerHTML = subjects
    .map(
      (s) => `
      <tr>
        <td class="fw-semibold text-primary">${escapeHtml(s.code)}</td>
        <td class="fw-medium">${escapeHtml(s.name)}</td>
        <td><span class="badge bg-primary-subtle text-primary">${escapeHtml(s.department)}</span></td>
        <td>Semester ${s.semester}</td>
        <td class="text-end">
          <button class="btn btn-sm btn-outline-danger" onclick="openDeleteModal('subject', ${s.id}, '${escapeHtml(s.code)} - ${escapeHtml(s.name)}')">
            Delete
          </button>
        </td>
      </tr>
    `
    )
    .join("");
}

function openAddSubjectModal() {
  document.getElementById("subModalCode").value = "";
  document.getElementById("subModalName").value = "";
  document.getElementById("subModalDept").value = "CSE";
  document.getElementById("subModalSem").value = "5";
  subjectFormModalInstance.show();
}

async function handleSubjectFormSubmit(e) {
  e.preventDefault();
  const payload = {
    code: document.getElementById("subModalCode").value.trim().toUpperCase(),
    name: document.getElementById("subModalName").value.trim(),
    department: document.getElementById("subModalDept").value,
    semester: Number(document.getElementById("subModalSem").value),
  };

  try {
    const res = await apiRequest("/api/teacher/subjects", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showToast(res.message, "success");
    subjectFormModalInstance.hide();
    teacherState.metadata = await apiRequest("/api/teacher/metadata");
    populateDeptAndSemSelects();
    renderSubjectsTable();
  } catch (err) {
    showToast(err.message, "danger");
  }
}

async function handleConfirmDelete() {
  if (!teacherState.pendingDelete) return;
  const { type, id } = teacherState.pendingDelete;
  try {
    if (type === "subject") {
      const res = await apiRequest(`/api/teacher/subjects/${id}`, { method: "DELETE" });
      showToast(res.message, "success");
      teacherState.metadata = await apiRequest("/api/teacher/metadata");
      populateDeptAndSemSelects();
      renderSubjectsTable();
    } else {
      const res = await apiRequest(`/api/teacher/students/${id}`, { method: "DELETE" });
      showToast(res.message, "success");
      await loadStudents();
    }
    deleteConfirmModalInstance.hide();
    teacherState.pendingDelete = null;
    loadOverview();
  } catch (err) {
    showToast(err.message, "danger");
  }
}

/* ---------------- MANAGE ATTENDANCE ---------------- */

async function loadAttendanceSheet() {
  const department = document.getElementById("attDeptSelect").value;
  const semester = document.getElementById("attSemSelect").value;
  const subjectId = document.getElementById("attSubjectSelect").value;
  const dateVal = document.getElementById("attDateInput").value;

  const card = document.getElementById("attendanceSheetCard");
  if (!department || !semester || !subjectId || !dateVal) {
    card.classList.add("d-none");
    return;
  }

  try {
    const params = new URLSearchParams({
      department,
      semester,
      subject_id: subjectId,
      date: dateVal,
    });
    const data = await apiRequest(`/api/teacher/attendance?${params.toString()}`);
    teacherState.attendanceSession = data;
    renderAttendanceSheet(data);
  } catch (err) {
    showToast(err.message, "danger");
  }
}

function renderAttendanceSheet(sessionData) {
  const card = document.getElementById("attendanceSheetCard");
  card.classList.remove("d-none");

  document.getElementById("attendanceSheetTitle").textContent =
    `${sessionData.subject.code} - ${sessionData.subject.name}`;
  document.getElementById("attendanceSessionNote").textContent =
    `${sessionData.department} • Semester ${sessionData.semester} • Date: ${sessionData.date}`;

  const warningBanner = document.getElementById("duplicateWarningBanner");
  const submitBtn = document.getElementById("submitAttendanceBtn");

  if (sessionData.already_marked) {
    warningBanner.classList.remove("d-none");
    submitBtn.textContent = "Update Attendance";
    submitBtn.className = "btn btn-warning px-4 fw-semibold text-dark";
  } else {
    warningBanner.classList.add("d-none");
    submitBtn.textContent = "Save Attendance";
    submitBtn.className = "btn btn-primary px-4 fw-semibold";
  }

  const tbody = document.getElementById("attendanceStudentsBody");
  if (!sessionData.students.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">No students registered in ${escapeHtml(sessionData.department)} Semester ${sessionData.semester}.</td></tr>`;
    submitBtn.disabled = true;
    updateAttendanceLiveSummary();
    return;
  }

  submitBtn.disabled = false;
  tbody.innerHTML = sessionData.students
    .map(
      (st, idx) => `
      <tr>
        <td class="text-muted">${idx + 1}</td>
        <td class="fw-semibold text-primary">${escapeHtml(st.usn)}</td>
        <td class="fw-medium">${escapeHtml(st.name)}</td>
        <td class="text-muted small">${escapeHtml(st.email)}</td>
        <td class="text-end">
          <div class="status-toggle-group" role="group">
            <button
              type="button"
              class="status-toggle-btn ${st.status === "Present" ? "active-present" : ""}"
              onclick="setStudentAttendanceStatus(${st.student_id}, 'Present')"
            >
              Present
            </button>
            <button
              type="button"
              class="status-toggle-btn ${st.status === "Absent" ? "active-absent" : ""}"
              onclick="setStudentAttendanceStatus(${st.student_id}, 'Absent')"
            >
              Absent
            </button>
          </div>
        </td>
      </tr>
    `
    )
    .join("");

  updateAttendanceLiveSummary();
}

function setStudentAttendanceStatus(studentId, status) {
  if (!teacherState.attendanceSession) return;
  const student = teacherState.attendanceSession.students.find((s) => s.student_id === studentId);
  if (!student) return;
  student.status = status;
  renderAttendanceSheet(teacherState.attendanceSession);
}

function markAllAttendance(status) {
  if (!teacherState.attendanceSession) return;
  teacherState.attendanceSession.students.forEach((s) => {
    s.status = status;
  });
  renderAttendanceSheet(teacherState.attendanceSession);
}

function updateAttendanceLiveSummary() {
  const badge = document.getElementById("attendanceLiveSummary");
  if (!teacherState.attendanceSession || !teacherState.attendanceSession.students.length) {
    badge.textContent = "0 Students";
    return;
  }
  const total = teacherState.attendanceSession.students.length;
  const present = teacherState.attendanceSession.students.filter((s) => s.status === "Present").length;
  const absent = total - present;
  badge.textContent = `Present: ${present} | Absent: ${absent} | Total: ${total}`;
}

async function submitAttendanceSession() {
  const sess = teacherState.attendanceSession;
  if (!sess || !sess.students.length) return;

  const payload = {
    department: sess.department,
    semester: sess.semester,
    subject_id: sess.subject.id,
    date: sess.date,
    records: sess.students.map((s) => ({
      student_id: s.student_id,
      status: s.status,
    })),
  };

  const method = sess.already_marked ? "PUT" : "POST";
  const btn = document.getElementById("submitAttendanceBtn");
  btn.disabled = true;

  try {
    const res = await apiRequest("/api/teacher/attendance", {
      method,
      body: JSON.stringify(payload),
    });
    showToast(res.message, "success");
    await loadAttendanceSheet();
    loadOverview();
  } catch (err) {
    showToast(err.message, "danger");
    btn.disabled = false;
  }
}

/* ---------------- ATTENDANCE REPORTS ---------------- */

function switchReportPane(reportType) {
  teacherState.activeReportType = reportType;
  document.querySelectorAll("#reportTypeTabs .nav-link").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.report === reportType);
  });

  const paneMap = {
    subject: "reportSubjectPane",
    student: "reportStudentPane",
    daily: "reportDailyPane",
    monthly: "reportMonthlyPane",
  };
  Object.entries(paneMap).forEach(([key, paneId]) => {
    document.getElementById(paneId).classList.toggle("d-none", key !== reportType);
  });

  loadActiveReport();
}

function loadActiveReport() {
  if (teacherState.activeReportType === "subject") loadSubjectReport();
  if (teacherState.activeReportType === "student") loadIndividualStudentReport();
  if (teacherState.activeReportType === "daily") loadDailyReport();
  if (teacherState.activeReportType === "monthly") loadMonthlyReport();
}

async function loadSubjectReport() {
  const dept = document.getElementById("repSubDept").value;
  const sem = document.getElementById("repSubSem").value;
  const params = new URLSearchParams();
  if (dept) params.set("department", dept);
  if (sem) params.set("semester", sem);

  try {
    const data = await apiRequest(`/api/teacher/reports/overview?${params.toString()}`);
    const tbody = document.getElementById("reportSubjectBody");
    if (!data.subject_wise.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted py-4">No subject records found.</td></tr>`;
    } else {
      tbody.innerHTML = data.subject_wise
        .map(
          (s) => `
          <tr>
            <td class="fw-semibold text-primary">${escapeHtml(s.code)}</td>
            <td>${escapeHtml(s.name)}</td>
            <td>${escapeHtml(s.department)} / Sem ${s.semester}</td>
            <td>${s.total_classes}</td>
            <td class="text-success fw-semibold">${s.present}</td>
            <td class="text-danger fw-semibold">${s.absent}</td>
            <td>${renderPercentageBadge(s.percentage)}</td>
          </tr>
        `
        )
        .join("");
    }

    destroyChart("reportSubject");
    const ctx = document.getElementById("reportSubjectChart").getContext("2d");
    teacherState.charts.reportSubject = new Chart(ctx, {
      type: "bar",
      data: {
        labels: data.subject_wise.map((s) => `${s.code}`),
        datasets: [
          {
            label: "Attendance %",
            data: data.subject_wise.map((s) => s.percentage),
            backgroundColor: data.subject_wise.map((s) => (s.percentage >= 75 ? "#2563eb" : "#ef4444")),
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, max: 100, ticks: { callback: (v) => `${v}%` } } },
      },
    });
  } catch (err) {
    showToast(err.message, "danger");
  }
}

function populateStudentReportSelector() {
  const sel = document.getElementById("repStudentSelect");
  if (!sel) return;
  const current = sel.value;
  sel.innerHTML = teacherState.students
    .map((s) => `<option value="${s.id}">${escapeHtml(s.usn)} - ${escapeHtml(s.name)} (${escapeHtml(s.department)} Sem ${s.semester})</option>`)
    .join("");
  if (current && teacherState.students.some((s) => String(s.id) === current)) {
    sel.value = current;
  }
}

async function openStudentReportFromAnywhere(studentId) {
  switchSection("reportsSection");
  if (!teacherState.students.length) {
    await loadStudents();
  }
  document.getElementById("repStudentSelect").value = String(studentId);
  switchReportPane("student");
}

async function loadIndividualStudentReport() {
  if (!teacherState.students.length) {
    await loadStudents();
  }
  const studentId = document.getElementById("repStudentSelect").value;
  if (!studentId) return;

  try {
    const data = await apiRequest(`/api/teacher/reports/student/${studentId}`);
    document.getElementById("repStudentContent").classList.remove("d-none");

    const st = data.student;
    const ov = data.overview;
    document.getElementById("repStuName").textContent = `${st.name} (${st.usn})`;
    document.getElementById("repStuMeta").textContent =
      `${st.department} • Semester ${st.semester} • ${st.email} • Attended ${ov.present} of ${ov.total_classes} classes`;
    document.getElementById("repStuPctBadge").innerHTML = renderPercentageBadge(ov.percentage);

    const subBody = document.getElementById("repStuSubjectsBody");
    subBody.innerHTML = data.subjects
      .map(
        (s) => `
        <tr>
          <td><strong>${escapeHtml(s.code)}</strong> - ${escapeHtml(s.name)}</td>
          <td>${s.total_classes}</td>
          <td class="text-success fw-semibold">${s.present}</td>
          <td class="text-danger fw-semibold">${s.absent}</td>
          <td>${renderPercentageBadge(s.percentage)}</td>
        </tr>
      `
      )
      .join("");

    const histBody = document.getElementById("repStuHistoryBody");
    histBody.innerHTML = data.history.length
      ? data.history
          .map(
            (h) => `
            <tr>
              <td>${escapeHtml(h.date)}</td>
              <td class="fw-semibold">${escapeHtml(h.subject_code)}</td>
              <td>${escapeHtml(h.subject_name)}</td>
              <td>
                <span class="${h.status === "Present" ? "badge-status-green" : "badge-status-red"}">
                  ${escapeHtml(h.status)}
                </span>
              </td>
            </tr>
          `
          )
          .join("")
      : `<tr><td colspan="4" class="text-center text-muted py-4">No attendance history yet.</td></tr>`;

    destroyChart("reportStudent");
    const ctx = document.getElementById("reportStudentChart").getContext("2d");
    teacherState.charts.reportStudent = new Chart(ctx, {
      type: "bar",
      data: {
        labels: data.subjects.map((s) => s.code),
        datasets: [
          {
            label: "Attendance %",
            data: data.subjects.map((s) => s.percentage),
            backgroundColor: data.subjects.map((s) => (s.percentage >= 75 ? "#16a34a" : "#dc2626")),
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, max: 100, ticks: { callback: (v) => `${v}%` } } },
      },
    });
  } catch (err) {
    showToast(err.message, "danger");
  }
}

async function loadDailyReport() {
  const dateVal = document.getElementById("repDailyDate").value || getTodayIso();
  const dept = document.getElementById("repDailyDept").value;
  const sem = document.getElementById("repDailySem").value;
  const subId = document.getElementById("repDailySubject").value;

  const params = new URLSearchParams({ date: dateVal });
  if (dept) params.set("department", dept);
  if (sem) params.set("semester", sem);
  if (subId) params.set("subject_id", subId);

  try {
    const data = await apiRequest(`/api/teacher/reports/daily?${params.toString()}`);
    document.getElementById("repDailySummary").textContent =
      `Total: ${data.summary.total} | Present: ${data.summary.present} | Absent: ${data.summary.absent} (${data.summary.percentage}%)`;

    const tbody = document.getElementById("repDailyBody");
    tbody.innerHTML = data.records.length
      ? data.records
          .map(
            (r) => `
            <tr>
              <td>${escapeHtml(r.date)}</td>
              <td class="fw-semibold text-primary">${escapeHtml(r.usn)}</td>
              <td>${escapeHtml(r.student_name)}</td>
              <td>${escapeHtml(r.department)} / Sem ${r.semester}</td>
              <td>${escapeHtml(r.subject_code)} - ${escapeHtml(r.subject_name)}</td>
              <td>
                <span class="${r.status === "Present" ? "badge-status-green" : "badge-status-red"}">
                  ${escapeHtml(r.status)}
                </span>
              </td>
            </tr>
          `
          )
          .join("")
      : `<tr><td colspan="6" class="text-center text-muted py-4">No attendance records found for ${escapeHtml(data.date)}.</td></tr>`;
  } catch (err) {
    showToast(err.message, "danger");
  }
}

async function loadMonthlyReport() {
  const month = document.getElementById("repMonthlyMonth").value || getCurrentMonthIso();
  const dept = document.getElementById("repMonthlyDept").value;
  const sem = document.getElementById("repMonthlySem").value;
  const subId = document.getElementById("repMonthlySubject").value;

  const params = new URLSearchParams({ month });
  if (dept) params.set("department", dept);
  if (sem) params.set("semester", sem);
  if (subId) params.set("subject_id", subId);

  try {
    const data = await apiRequest(`/api/teacher/reports/monthly?${params.toString()}`);
    const tbody = document.getElementById("repMonthlyBody");
    tbody.innerHTML = data.students.length
      ? data.students
          .map(
            (s) => `
            <tr>
              <td class="fw-semibold text-primary">${escapeHtml(s.usn)}</td>
              <td>${escapeHtml(s.student_name)}</td>
              <td>${escapeHtml(s.department)} / Sem ${s.semester}</td>
              <td>${s.total_classes}</td>
              <td class="text-success fw-semibold">${s.present}</td>
              <td class="text-danger fw-semibold">${s.absent}</td>
              <td>${renderPercentageBadge(s.percentage)}</td>
            </tr>
          `
          )
          .join("")
      : `<tr><td colspan="7" class="text-center text-muted py-4">No records found for ${escapeHtml(data.month)}.</td></tr>`;

    destroyChart("reportMonthly");
    const ctx = document.getElementById("reportMonthlyChart").getContext("2d");
    teacherState.charts.reportMonthly = new Chart(ctx, {
      type: "line",
      data: {
        labels: data.daily_breakdown.map((d) => d.date),
        datasets: [
          {
            label: "Present",
            data: data.daily_breakdown.map((d) => d.present),
            borderColor: "#16a34a",
            backgroundColor: "rgba(22, 163, 74, 0.12)",
            fill: true,
            tension: 0.25,
          },
          {
            label: "Absent",
            data: data.daily_breakdown.map((d) => d.absent),
            borderColor: "#dc2626",
            backgroundColor: "rgba(220, 38, 38, 0.1)",
            fill: true,
            tension: 0.25,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true } },
      },
    });
  } catch (err) {
    showToast(err.message, "danger");
  }
}

function exportCurrentReportCsv() {
  const type = teacherState.activeReportType;
  const params = new URLSearchParams({ type });

  if (type === "subject") {
    const dept = document.getElementById("repSubDept").value;
    const sem = document.getElementById("repSubSem").value;
    if (dept) params.set("department", dept);
    if (sem) params.set("semester", sem);
  } else if (type === "student") {
    const sid = document.getElementById("repStudentSelect").value;
    if (!sid) {
      showToast("Please select a student first.", "warning");
      return;
    }
    params.set("student_id", sid);
  } else if (type === "daily") {
    params.set("date", document.getElementById("repDailyDate").value || getTodayIso());
    const dept = document.getElementById("repDailyDept").value;
    const sem = document.getElementById("repDailySem").value;
    const sub = document.getElementById("repDailySubject").value;
    if (dept) params.set("department", dept);
    if (sem) params.set("semester", sem);
    if (sub) params.set("subject_id", sub);
  } else if (type === "monthly") {
    params.set("month", document.getElementById("repMonthlyMonth").value || getCurrentMonthIso());
    const dept = document.getElementById("repMonthlyDept").value;
    const sem = document.getElementById("repMonthlySem").value;
    const sub = document.getElementById("repMonthlySubject").value;
    if (dept) params.set("department", dept);
    if (sem) params.set("semester", sem);
    if (sub) params.set("subject_id", sub);
  }

  window.location.href = `/api/teacher/reports/export?${params.toString()}`;
}

/* ---------------- INIT ---------------- */

document.addEventListener("DOMContentLoaded", async () => {
  initSidebarDrawer();
  studentFormModalInstance = new bootstrap.Modal(document.getElementById("studentFormModal"));
  subjectFormModalInstance = new bootstrap.Modal(document.getElementById("subjectFormModal"));
  deleteConfirmModalInstance = new bootstrap.Modal(document.getElementById("deleteConfirmModal"));

  const todayIso = getTodayIso();
  const attDateInput = document.getElementById("attDateInput");
  attDateInput.value = todayIso;
  attDateInput.max = todayIso;
  document.getElementById("repDailyDate").value = todayIso;
  document.getElementById("repMonthlyMonth").value = getCurrentMonthIso();

  document.querySelectorAll(".sidebar-link").forEach((btn) => {
    btn.addEventListener("click", () => switchSection(btn.dataset.section));
  });

  document.getElementById("sidebarLogoutBtn").addEventListener("click", performLogout);
  document.getElementById("topbarLogoutBtn").addEventListener("click", performLogout);

  // Student section listeners
  document.getElementById("openAddStudentBtn").addEventListener("click", openAddStudentModal);
  document.getElementById("studentModalForm").addEventListener("submit", handleStudentFormSubmit);
  document.getElementById("openAddSubjectBtn").addEventListener("click", openAddSubjectModal);
  document.getElementById("subjectModalForm").addEventListener("submit", handleSubjectFormSubmit);
  document.getElementById("confirmDeleteBtn").addEventListener("click", handleConfirmDelete);
  document.getElementById("studentSearchInput").addEventListener("input", loadStudents);
  document.getElementById("studentDeptFilter").addEventListener("change", loadStudents);
  document.getElementById("studentSemFilter").addEventListener("change", loadStudents);
  document.getElementById("resetStudentFiltersBtn").addEventListener("click", () => {
    document.getElementById("studentSearchInput").value = "";
    document.getElementById("studentDeptFilter").value = "";
    document.getElementById("studentSemFilter").value = "";
    loadStudents();
  });

  // Attendance section listeners (auto-load on change!)
  document.getElementById("attDeptSelect").addEventListener("change", () => {
    updateAttendanceSubjectsDropdown();
    loadAttendanceSheet();
  });
  document.getElementById("attSemSelect").addEventListener("change", () => {
    updateAttendanceSubjectsDropdown();
    loadAttendanceSheet();
  });
  document.getElementById("attSubjectSelect").addEventListener("change", loadAttendanceSheet);
  document.getElementById("attDateInput").addEventListener("change", loadAttendanceSheet);
  document.getElementById("loadAttendanceBtn").addEventListener("click", loadAttendanceSheet);
  document.getElementById("markAllPresentBtn").addEventListener("click", () => markAllAttendance("Present"));
  document.getElementById("markAllAbsentBtn").addEventListener("click", () => markAllAttendance("Absent"));
  document.getElementById("submitAttendanceBtn").addEventListener("click", submitAttendanceSession);

  // Reports listeners
  document.querySelectorAll("#reportTypeTabs .nav-link").forEach((btn) => {
    btn.addEventListener("click", () => switchReportPane(btn.dataset.report));
  });
  document.getElementById("loadSubjectReportBtn").addEventListener("click", loadSubjectReport);
  document.getElementById("loadStudentReportBtn").addEventListener("click", loadIndividualStudentReport);
  document.getElementById("repStudentSelect").addEventListener("change", loadIndividualStudentReport);
  document.getElementById("loadDailyReportBtn").addEventListener("click", loadDailyReport);
  document.getElementById("loadMonthlyReportBtn").addEventListener("click", loadMonthlyReport);
  document.getElementById("exportCsvBtn").addEventListener("click", exportCurrentReportCsv);
  document.getElementById("printReportBtn").addEventListener("click", () => window.print());

  try {
    teacherState.metadata = await apiRequest("/api/teacher/metadata");
    if (teacherState.metadata.teacher) {
      document.getElementById("sidebarTeacherName").textContent = teacherState.metadata.teacher.name;
      document.getElementById("topbarTeacherBadge").textContent =
        `${teacherState.metadata.teacher.name} (${teacherState.metadata.teacher.department})`;
    }
    populateDeptAndSemSelects();
    await loadOverview();
    await loadStudents();
    renderSubjectsTable();
  } catch (err) {
    showToast(err.message, "danger");
  }
});
