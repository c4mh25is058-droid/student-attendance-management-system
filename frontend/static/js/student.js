/* Student Dashboard controller (unified view, strictly read-only) */

let studentSubjectChartInstance = null;

function jumpToStudentSection(btn) {
  document.querySelectorAll(".sidebar-link").forEach((el) => el.classList.remove("active"));
  btn.classList.add("active");

  const target = btn.dataset.target;
  if (target === "top") {
    window.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }
  const el = document.getElementById(target);
  if (el) {
    el.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

async function loadStudentDashboard() {
  try {
    const data = await apiRequest("/api/student/dashboard");
    const { profile, overview, subjects } = data;

    // Sidebar & Topbar
    document.getElementById("sidebarStudentUsn").textContent = `${profile.name} (${profile.usn})`;
    document.getElementById("topbarStudentBadge").textContent =
      `${profile.usn} • ${profile.department} Sem ${profile.semester}`;

    // Profile Card
    document.getElementById("profName").textContent = profile.name;
    document.getElementById("profUsn").textContent = profile.usn;
    document.getElementById("profDeptSem").textContent = `${profile.department} • Semester ${profile.semester}`;
    document.getElementById("profEmail").textContent = profile.email;

    // Overview KPIs
    document.getElementById("stuKpiTotal").textContent = overview.total_classes;
    document.getElementById("stuKpiPresent").textContent = overview.present_classes;
    document.getElementById("stuKpiAbsent").textContent = overview.absent_classes;

    const pctEl = document.getElementById("stuKpiPct");
    pctEl.textContent = `${overview.attendance_percentage}%`;
    pctEl.className = `kpi-value ${overview.status_color === "red" ? "text-danger" : "text-success"}`;

    // Progress Bar & Status Pill
    const statusPill = document.getElementById("ovStatusPill");
    const progressBar = document.getElementById("ovProgressBar");
    const isRed = overview.status_color === "red";

    statusPill.textContent = `${overview.attendance_percentage}%`;
    statusPill.className = isRed ? "badge-status-red" : "badge-status-green";

    progressBar.style.width = `${Math.min(100, Math.max(0, overview.attendance_percentage))}%`;
    progressBar.className = `h-100 ${isRed ? "att-progress-bar-red" : "att-progress-bar-green"}`;

    // Warning Alert (<75% or >=75% banner)
    const alertEl = document.getElementById("attendanceStatusAlert");
    alertEl.classList.remove("d-none", "alert-danger", "alert-success");
    if (overview.is_below_threshold) {
      alertEl.classList.add("alert-danger");
      alertEl.innerHTML = `
        <strong>Low Attendance Warning:</strong> ${escapeHtml(overview.warning_message)}
      `;
    } else if (overview.total_classes > 0) {
      alertEl.classList.add("alert-success");
      alertEl.innerHTML = `
        <strong>Good Standing:</strong> Your overall attendance is <strong>${overview.attendance_percentage}%</strong>, meeting the 75% minimum requirement.
      `;
    } else {
      alertEl.classList.add("d-none");
    }

    // Subject-wise Table
    const subBody = document.getElementById("studentSubjectsBody");
    if (!subjects.length) {
      subBody.innerHTML = `<tr><td colspan="5" class="text-center text-muted py-4">No subjects found for your semester.</td></tr>`;
    } else {
      subBody.innerHTML = subjects
        .map((s) => {
          const badgeCls = s.status_color === "red" ? "badge-status-red" : "badge-status-green";
          const barCls = s.status_color === "red" ? "att-progress-bar-red" : "att-progress-bar-green";
          return `
            <tr>
              <td>
                <div class="fw-semibold text-dark">${escapeHtml(s.subject_name)}</div>
                <div class="small text-muted">${escapeHtml(s.subject_code)}</div>
              </td>
              <td>${s.total_classes}</td>
              <td class="text-success fw-semibold">${s.present}</td>
              <td class="text-danger fw-semibold">${s.absent}</td>
              <td>
                <div class="d-flex align-items-center gap-2">
                  <span class="${badgeCls}">${s.attendance_percentage}%</span>
                  <div class="att-progress flex-grow-1 d-none d-sm-block" style="min-width: 70px; height: 8px;">
                    <div class="${barCls} h-100" style="width: ${s.attendance_percentage}%;"></div>
                  </div>
                </div>
              </td>
            </tr>
          `;
        })
        .join("");
    }

    // Populate history subject filter
    const histSubSel = document.getElementById("histSubjectFilter");
    histSubSel.innerHTML = `<option value="">All Subjects</option>` +
      subjects
        .map((s) => `<option value="${s.subject_id}">${escapeHtml(s.subject_code)} - ${escapeHtml(s.subject_name)}</option>`)
        .join("");

    // Render Chart
    if (studentSubjectChartInstance) {
      studentSubjectChartInstance.destroy();
    }
    const ctx = document.getElementById("studentSubjectChart").getContext("2d");
    studentSubjectChartInstance = new Chart(ctx, {
      type: "bar",
      data: {
        labels: subjects.map((s) => s.subject_code),
        datasets: [
          {
            label: "Attendance %",
            data: subjects.map((s) => s.attendance_percentage),
            backgroundColor: subjects.map((s) => (s.status_color === "red" ? "#dc2626" : "#16a34a")),
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            max: 100,
            ticks: { callback: (v) => `${v}%` },
          },
        },
      },
    });
  } catch (err) {
    showToast(err.message, "danger");
  }
}

async function loadStudentHistory() {
  const subjectId = document.getElementById("histSubjectFilter").value;
  const exactDate = document.getElementById("histDateFilter").value;

  const params = new URLSearchParams();
  if (subjectId) params.set("subject_id", subjectId);
  if (exactDate) params.set("date", exactDate);

  try {
    const data = await apiRequest(`/api/student/history?${params.toString()}`);
    document.getElementById("stuHistorySummaryBadge").textContent =
      `Classes: ${data.summary.total} | Present: ${data.summary.present} | Absent: ${data.summary.absent} (${data.summary.percentage}%)`;

    const tbody = document.getElementById("studentHistoryBody");
    if (!data.records.length) {
      tbody.innerHTML = `<tr><td colspan="4" class="text-center text-muted py-4">No attendance records match your filter.</td></tr>`;
      return;
    }

    tbody.innerHTML = data.records
      .map(
        (r) => `
        <tr>
          <td class="fw-medium">${escapeHtml(r.date)}</td>
          <td class="fw-semibold text-primary">${escapeHtml(r.subject_code)}</td>
          <td>${escapeHtml(r.subject_name)}</td>
          <td>
            <span class="${r.status === "Present" ? "badge-status-green" : "badge-status-red"}">
              ${escapeHtml(r.status)}
            </span>
          </td>
        </tr>
      `
      )
      .join("");
  } catch (err) {
    showToast(err.message, "danger");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  initSidebarDrawer();

  document.querySelectorAll(".sidebar-link").forEach((btn) => {
    btn.addEventListener("click", () => jumpToStudentSection(btn));
  });

  document.getElementById("sidebarLogoutBtn").addEventListener("click", performLogout);
  document.getElementById("topbarLogoutBtn").addEventListener("click", performLogout);
  document.getElementById("printStudentReportBtn").addEventListener("click", () => window.print());

  document.getElementById("histSubjectFilter").addEventListener("change", loadStudentHistory);
  document.getElementById("histDateFilter").addEventListener("change", loadStudentHistory);
  document.getElementById("applyHistoryFilterBtn").addEventListener("click", loadStudentHistory);
  document.getElementById("resetHistoryFilterBtn").addEventListener("click", () => {
    document.getElementById("histSubjectFilter").value = "";
    document.getElementById("histDateFilter").value = "";
    loadStudentHistory();
  });

  await loadStudentDashboard();
  await loadStudentHistory();
});
