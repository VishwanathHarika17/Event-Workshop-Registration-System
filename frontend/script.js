/**
 * EventPulse - Event & Workshop Registration System
 * Modern Dashboard Controller with Authentication & Role-Based Workflows
 */

// Application State
const state = {
  currentUser: null,
  activeTab: 'overview',
  events: [],
  registrations: [],
  myRegistrations: [],
  myCertificates: [],
  recommendations: [],
  adminFeedback: null,
  calendarDate: new Date('2026-11-01'),
  stats: null,
  eventsViewMode: 'grid', // 'grid' | 'table'
  charts: {
    attendance: null,
    category: null
  }
};

// DOM Ready
document.addEventListener('DOMContentLoaded', async () => {
  initNavigation();
  initModals();
  initAuthUI();
  initEventListeners();
  initCertificateVerification();
  initFeedbackSystem();
  initCalendar();
  initRecommendations();
  
  await checkAuth();
  await loadAllData();
});

// -------------------------------------------------------------
// Authentication & Role Management
// -------------------------------------------------------------

async function checkAuth() {
  try {
    const res = await fetch('/api/auth/me');
    const json = await res.json();
    if (json.success && json.data) {
      state.currentUser = json.data;
    } else {
      state.currentUser = null;
    }
  } catch (err) {
    state.currentUser = null;
  }
  updateAuthUI();
}

function updateAuthUI() {
  const authContainer = document.getElementById('user-auth-area');
  const user = state.currentUser;

  // Toggle admin/student UI visibility
  const isAdmin = user && user.role === 'admin';
  const isStudent = user && user.role === 'student';

  document.querySelectorAll('.admin-only').forEach(el => {
    el.style.display = isAdmin ? '' : 'none';
  });

  const adminNav = document.querySelectorAll('.admin-nav-section, #nav-all-registrations, #nav-scanner, #nav-feedback-admin');
  adminNav.forEach(el => {
    el.style.display = isAdmin ? '' : 'none';
  });

  const studentNav = document.querySelectorAll('.student-nav-section, #nav-my-tickets, #nav-certificates, #nav-recommendations');
  studentNav.forEach(el => {
    el.style.display = user ? '' : 'none';
  });

  const notifBell = document.getElementById('notification-bell-wrap');
  if (notifBell) {
    notifBell.style.display = user ? 'block' : 'none';
    if (user) checkUnreadNotifications();
  }

  if (!authContainer) return;

  if (user) {
    const initials = (user.name || 'User')
      .split(' ')
      .map(n => n[0])
      .join('')
      .substring(0, 2)
      .toUpperCase();

    const roleClass = user.role === 'admin' ? 'admin' : 'student';
    const roleLabel = user.role === 'admin' ? 'Administrator' : 'Student';

    authContainer.innerHTML = `
      <div class="user-profile-badge">
        <div class="user-avatar-circle">${initials}</div>
        <div class="user-profile-info">
          <span class="user-profile-name">${escapeHtml(user.name)}</span>
          <span class="user-profile-role role-tag ${roleClass}">${roleLabel}</span>
        </div>
        <button class="btn btn-outline btn-sm" id="btn-logout" title="Sign Out" style="margin-left: 6px; padding: 4px 8px;">
          <i class="fa-solid fa-right-from-bracket"></i>
        </button>
      </div>
    `;

    document.getElementById('btn-logout')?.addEventListener('click', handleLogout);

    // Pre-fill attendee booking form
    const nameInput = document.getElementById('portal-attendee-name');
    const emailInput = document.getElementById('portal-attendee-email');
    const orgInput = document.getElementById('portal-attendee-org');
    if (nameInput && !nameInput.value) nameInput.value = user.name;
    if (emailInput && !emailInput.value) emailInput.value = user.email;
    if (orgInput && !orgInput.value && user.organization) orgInput.value = user.organization;
  } else {
    authContainer.innerHTML = `
      <button class="btn btn-secondary btn-sm" id="btn-open-auth-modal">
        <i class="fa-solid fa-arrow-right-to-bracket"></i> Sign In
      </button>
    `;
    document.getElementById('btn-open-auth-modal')?.addEventListener('click', () => openAuthModal());
  }
}

async function handleLogout() {
  try {
    const res = await fetch('/api/auth/logout', { method: 'POST' });
    const json = await res.json();
    if (json.success) {
      state.currentUser = null;
      showToast('Logged out successfully.', 'info');
      updateAuthUI();
      loadAllData();
      navigateToTab('overview');
    }
  } catch (err) {
    showToast('Error logging out.', 'error');
  }
}

function initAuthUI() {
  const signinBtn = document.getElementById('auth-tab-signin-btn');
  const signupBtn = document.getElementById('auth-tab-signup-btn');
  const signinForm = document.getElementById('form-signin');
  const signupForm = document.getElementById('form-signup');

  signinBtn?.addEventListener('click', () => {
    signinBtn.classList.add('active');
    signupBtn.classList.remove('active');
    signinForm.style.display = 'block';
    signupForm.style.display = 'none';
  });

  signupBtn?.addEventListener('click', () => {
    signupBtn.classList.add('active');
    signinBtn.classList.remove('active');
    signupForm.style.display = 'block';
    signinForm.style.display = 'none';
  });

  // Quick Demo Logins
  document.getElementById('btn-quick-admin')?.addEventListener('click', () => {
    document.getElementById('signin-email').value = 'admin@eventpulse.edu';
    document.getElementById('signin-password').value = 'Admin@123';
  });

  document.getElementById('btn-quick-student')?.addEventListener('click', () => {
    document.getElementById('signin-email').value = 'student@eventpulse.edu';
    document.getElementById('signin-password').value = 'Student@123';
  });

  // Sign In Form Submission
  signinForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const email = document.getElementById('signin-email').value.trim();
    const password = document.getElementById('signin-password').value;

    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password })
      });
      const json = await res.json();
      if (!json.success) throw new Error(json.error);

      state.currentUser = json.data;
      showToast(json.message, 'success');
      closeModal('modal-auth');
      updateAuthUI();
      await loadAllData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });

  // Sign Up Form Submission
  signupForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = document.getElementById('signup-name').value.trim();
    const email = document.getElementById('signup-email').value.trim();
    const password = document.getElementById('signup-password').value;
    const organization = document.getElementById('signup-org').value.trim();
    const interests = document.getElementById('signup-interests').value.trim();

    try {
      const res = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, email, password, organization, interests, role: 'student' })
      });
      const json = await res.json();
      if (!json.success) throw new Error(json.error);

      state.currentUser = json.data;
      showToast('Student account created successfully!', 'success');
      closeModal('modal-auth');
      updateAuthUI();
      await loadAllData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}

function openAuthModal(defaultTab = 'signin') {
  if (defaultTab === 'signup') {
    document.getElementById('auth-tab-signup-btn')?.click();
  } else {
    document.getElementById('auth-tab-signin-btn')?.click();
  }
  openModal('modal-auth');
}

// -------------------------------------------------------------
// Data Fetching & State Refresh
// -------------------------------------------------------------

async function loadAllData() {
  try {
    await Promise.all([
      loadDashboardStats(),
      loadEvents(),
      loadRegistrations(),
      loadMyRegistrations(),
      loadMyCertificates(),
      loadRecommendations()
    ]);
    renderCalendar();
  } catch (error) {
    showToast('Failed to load dashboard data. Check backend server.', 'error');
    console.error('Data loading error:', error);
  }
}

async function loadMyCertificates() {
  if (!state.currentUser) {
    state.myCertificates = [];
    const badge = document.getElementById('badge-certs-count');
    if (badge) badge.textContent = '0';
    renderMyCertificates();
    return;
  }

  try {
    const res = await fetch('/api/my-certificates');
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    state.myCertificates = json.data;
    const badge = document.getElementById('badge-certs-count');
    if (badge) badge.textContent = json.count || 0;
    renderMyCertificates();
  } catch (error) {
    console.error('Error fetching certificates:', error);
  }
}

async function loadDashboardStats() {
  try {
    const res = await fetch('/api/stats');
    const json = await res.json();
    if (!json.success) throw new Error(json.error);
    
    state.stats = json.data;
    renderKPIs(json.data.kpis);
    renderCharts(json.data);
    renderRecentActivity(json.data.recent_registrations);
    renderSpotlightEvents(json.data.events_breakdown);
  } catch (error) {
    console.error('Error fetching stats:', error);
  }
}

async function loadEvents() {
  try {
    const cat = document.getElementById('events-category-filter')?.value || 'all';
    const status = document.getElementById('events-status-filter')?.value || 'all';
    const search = document.getElementById('events-search-input')?.value || '';

    let url = `/api/events?category=${encodeURIComponent(cat)}&status=${encodeURIComponent(status)}`;
    if (search) url += `&search=${encodeURIComponent(search)}`;

    const res = await fetch(url);
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    state.events = json.data;
    document.getElementById('badge-events-count').textContent = json.count || 0;
    
    renderEvents();
    populateEventDropdowns();
  } catch (error) {
    console.error('Error fetching events:', error);
  }
}

async function loadRegistrations() {
  try {
    const eventId = document.getElementById('regs-event-filter')?.value || '';
    const status = document.getElementById('regs-status-filter')?.value || 'all';
    const search = document.getElementById('regs-search-input')?.value || '';

    let url = `/api/registrations?status=${encodeURIComponent(status)}`;
    if (eventId) url += `&event_id=${encodeURIComponent(eventId)}`;
    if (search) url += `&search=${encodeURIComponent(search)}`;

    const res = await fetch(url);
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    state.registrations = json.data;
    document.getElementById('badge-regs-count').textContent = json.count || 0;
    
    renderRegistrationsTable();
  } catch (error) {
    console.error('Error fetching registrations:', error);
  }
}

async function loadMyRegistrations() {
  if (!state.currentUser) {
    state.myRegistrations = [];
    document.getElementById('badge-my-tickets-count').textContent = '0';
    renderMyTickets();
    return;
  }

  try {
    const res = await fetch('/api/my-registrations');
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    state.myRegistrations = json.data;
    const activeTickets = json.data.filter(t => t.status !== 'Cancelled').length;
    document.getElementById('badge-my-tickets-count').textContent = activeTickets;
    renderMyTickets();
  } catch (error) {
    console.error('Error fetching my registrations:', error);
  }
}

// -------------------------------------------------------------
// UI Rendering - Overview & KPIs
// -------------------------------------------------------------

function renderKPIs(kpis) {
  if (!kpis) return;
  
  document.getElementById('kpi-total-events').textContent = kpis.total_events || 0;
  document.getElementById('kpi-events-sub').textContent = `${kpis.active_events || 0} Upcoming / Active`;

  document.getElementById('kpi-total-registrations').textContent = kpis.total_registrations || 0;
  document.getElementById('kpi-regs-sub').textContent = `${kpis.total_capacity || 0} Capacity pool`;

  document.getElementById('kpi-checkin-rate').textContent = `${kpis.checkin_rate || 0}%`;
  document.getElementById('kpi-checkins-count').textContent = `${kpis.total_checkins || 0} Attended`;

  document.getElementById('kpi-total-revenue').textContent = `$${Number(kpis.total_revenue || 0).toLocaleString(undefined, {minimumFractionDigits: 2})}`;
  document.getElementById('kpi-capacity-sub').textContent = `${kpis.capacity_utilization || 0}% Fill Rate`;
}

function renderCharts(statsData) {
  if (!statsData || !window.Chart) return;

  const eventsData = statsData.events_breakdown || [];
  const categoryData = statsData.category_data || [];

  const ctxAttendance = document.getElementById('chart-events-attendance')?.getContext('2d');
  if (ctxAttendance) {
    if (state.charts.attendance) {
      state.charts.attendance.destroy();
    }

    const labels = eventsData.map(e => e.title.length > 22 ? e.title.substring(0, 20) + '...' : e.title);
    const capacityValues = eventsData.map(e => e.capacity);
    const registeredValues = eventsData.map(e => e.registered);
    const checkedInValues = eventsData.map(e => e.checked_in);

    state.charts.attendance = new Chart(ctxAttendance, {
      type: 'bar',
      data: {
        labels: labels,
        datasets: [
          {
            label: 'Capacity (Seats)',
            data: capacityValues,
            backgroundColor: 'rgba(51, 65, 85, 0.65)',
            borderColor: '#475569',
            borderWidth: 1,
            borderRadius: 4
          },
          {
            label: 'Registered',
            data: registeredValues,
            backgroundColor: '#4f46e5',
            borderColor: '#6366f1',
            borderWidth: 1,
            borderRadius: 4
          },
          {
            label: 'Checked-in',
            data: checkedInValues,
            backgroundColor: '#10b981',
            borderColor: '#34d399',
            borderWidth: 1,
            borderRadius: 4
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: 'top',
            labels: { color: '#cbd5e1', font: { family: 'Plus Jakarta Sans', size: 12 } }
          },
          tooltip: {
            backgroundColor: '#1e293b',
            titleColor: '#fff',
            bodyColor: '#cbd5e1',
            borderColor: '#334155',
            borderWidth: 1,
            padding: 10
          }
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: '#94a3b8', font: { size: 11 } }
          },
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(255, 255, 255, 0.05)' },
            ticks: { color: '#94a3b8', precision: 0 }
          }
        }
      }
    });
  }

  const ctxCategory = document.getElementById('chart-category-distribution')?.getContext('2d');
  if (ctxCategory) {
    if (state.charts.category) {
      state.charts.category.destroy();
    }

    const catLabels = categoryData.map(c => c.category);
    const catCounts = categoryData.map(c => c.registration_count);
    const colorPalette = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b', '#ec4899', '#8b5cf6'];

    state.charts.category = new Chart(ctxCategory, {
      type: 'doughnut',
      data: {
        labels: catLabels,
        datasets: [{
          data: catCounts,
          backgroundColor: colorPalette.slice(0, catLabels.length),
          borderWidth: 2,
          borderColor: '#1e293b'
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: 'bottom',
            labels: { color: '#cbd5e1', boxWidth: 12, padding: 12, font: { size: 11 } }
          }
        },
        cutout: '70%'
      }
    });
  }
}

function renderRecentActivity(recentList) {
  const container = document.getElementById('recent-activity-list');
  if (!container) return;

  if (!recentList || recentList.length === 0) {
    container.innerHTML = '<p style="color: var(--text-muted); padding: 12px;">No recent registration activity.</p>';
    return;
  }

  container.innerHTML = recentList.map(item => {
    const initials = item.attendee_name
      .split(' ')
      .map(n => n[0])
      .join('')
      .substring(0, 2)
      .toUpperCase();

    const isCheckedIn = item.status === 'Checked-in';
    const statusTag = isCheckedIn
      ? '<span class="status-tag checked-in"><i class="fa-solid fa-check"></i> Checked-In</span>'
      : '<span class="status-tag confirmed"><i class="fa-solid fa-ticket"></i> Registered</span>';

    return `
      <div class="activity-item">
        <div class="activity-avatar">${initials}</div>
        <div class="activity-info">
          <div class="activity-name">
            <span>${escapeHtml(item.attendee_name)}</span>
            ${statusTag}
          </div>
          <div class="activity-event">${escapeHtml(item.event_title)}</div>
          <div class="activity-time">${escapeHtml(item.ticket_type)} Ticket &bull; ${escapeHtml(item.ticket_code || '')} &bull; ${formatDateTime(item.registered_at)}</div>
        </div>
      </div>
    `;
  }).join('');
}

function renderSpotlightEvents(eventsBreakdown) {
  const container = document.getElementById('spotlight-events-list');
  if (!container) return;

  if (!eventsBreakdown || eventsBreakdown.length === 0) {
    container.innerHTML = '<p style="color: var(--text-muted); padding: 12px;">No upcoming workshops.</p>';
    return;
  }

  const sorted = [...eventsBreakdown].sort((a, b) => {
    const rateA = a.capacity ? a.registered / a.capacity : 0;
    const rateB = b.capacity ? b.registered / b.capacity : 0;
    return rateB - rateA;
  }).slice(0, 4);

  container.innerHTML = sorted.map(ev => {
    const rate = Math.round((ev.registered / ev.capacity) * 100) || 0;
    let colorClass = 'green';
    if (rate >= 80) colorClass = 'red';
    else if (rate >= 50) colorClass = 'amber';

    return `
      <div class="spotlight-card">
        <div class="spotlight-main">
          <div>
            <div class="spotlight-title">${escapeHtml(ev.title)}</div>
            <div class="spotlight-meta">
              <span><i class="fa-regular fa-calendar"></i> ${escapeHtml(ev.date)}</span>
              <span><i class="fa-solid fa-tag"></i> ${escapeHtml(ev.category)}</span>
            </div>
          </div>
        </div>

        <div class="spotlight-capacity">
          <div class="capacity-text">${ev.registered} / ${ev.capacity} Seats (${rate}%)</div>
          <div class="progress-track">
            <div class="progress-bar ${colorClass}" style="width: ${Math.min(100, rate)}%"></div>
          </div>
        </div>
      </div>
    `;
  }).join('');
}

// -------------------------------------------------------------
// UI Rendering - Events Tab
// -------------------------------------------------------------

function renderEvents() {
  const gridContainer = document.getElementById('events-grid-view');
  const tableBody = document.getElementById('events-table-body');
  const isAdmin = state.currentUser && state.currentUser.role === 'admin';
  
  if (!state.events || state.events.length === 0) {
    const emptyHtml = `
      <div style="grid-column: 1 / -1; text-align: center; padding: 60px 20px; color: var(--text-muted);">
        <i class="fa-solid fa-calendar-xmark" style="font-size: 3rem; margin-bottom: 12px; opacity: 0.5;"></i>
        <h3>No Events Found</h3>
        <p>No events match your current filter criteria.</p>
        ${isAdmin ? `<button class="btn btn-primary" style="margin-top: 16px;" onclick="openCreateEventModal()">
          <i class="fa-solid fa-plus"></i> Create New Event
        </button>` : ''}
      </div>
    `;
    gridContainer.innerHTML = emptyHtml;
    tableBody.innerHTML = `<tr><td colspan="8" style="text-align: center; padding: 30px;">No events found.</td></tr>`;
    return;
  }

  // Render Grid View
  gridContainer.innerHTML = state.events.map(ev => {
    const fillPercent = Math.min(100, ev.occupancy_rate || 0);
    let progressColor = 'green';
    if (fillPercent >= 90) progressColor = 'red';
    else if (fillPercent >= 60) progressColor = 'amber';

    const priceLabel = Number(ev.price) === 0 ? 'FREE' : `$${Number(ev.price).toFixed(2)}`;
    const priceClass = Number(ev.price) === 0 ? 'badge-price free' : 'badge-price';
    const isFull = ev.is_full;

    const bannerImg = ev.image_url || 'https://images.unsplash.com/photo-1540575467063-178a50c2df87?w=800&auto=format&fit=crop&q=80';

    let actionButtonHtml = '';
    if (isFull) {
      actionButtonHtml = `
        <button class="btn btn-warning btn-sm" onclick="openWaitlistModal(${ev.id}, '${escapeHtml(ev.title)}')">
          <i class="fa-solid fa-clock-rotate-left"></i> Join Waitlist
        </button>
      `;
    } else {
      actionButtonHtml = `
        <button class="btn btn-primary btn-sm" onclick="openQuickRegisterModal(${ev.id})">
          <i class="fa-solid fa-user-plus"></i> Register
        </button>
      `;
    }

    return `
      <div class="event-card">
        <div class="event-card-banner" style="background-image: url('${escapeHtml(bannerImg)}')">
          <div class="event-card-overlay">
            <div class="event-badge-row">
              <span class="badge-category">${escapeHtml(ev.category)}</span>
              <span class="${priceClass}">${priceLabel}</span>
            </div>
            <div style="display: flex; gap: 6px; align-items: center; flex-wrap: wrap;">
              <span class="event-status-pill status-${ev.status.toLowerCase()}">${escapeHtml(ev.status)}</span>
              ${ev.availability_status === 'Full' || isFull ? 
                '<span class="badge-availability full"><i class="fa-solid fa-ban"></i> Full</span>' :
                ev.availability_status === 'Filling Fast' ?
                `<span class="badge-availability filling-fast"><i class="fa-solid fa-bolt"></i> Filling Fast (${ev.seats_remaining} left)</span>` :
                `<span class="badge-availability available"><i class="fa-solid fa-circle-check"></i> Available (${ev.seats_remaining} left)</span>`
              }
            </div>
          </div>
        </div>

        <div class="event-card-body">
          <h3 class="event-card-title">${escapeHtml(ev.title)}</h3>
          <p class="event-card-desc">${escapeHtml(ev.description || 'No description provided.')}</p>

          <div class="event-rating-row" style="display: flex; align-items: center; gap: 6px; margin: 6px 0 10px 0; font-size: 0.85rem;">
            ${(ev.avg_rating && ev.avg_rating > 0) ? `
              <span class="stars-gold"><i class="fa-solid fa-star"></i> <strong>${ev.avg_rating}</strong></span>
              <span class="text-muted" style="cursor: pointer; text-decoration: underline;" onclick="viewEventFeedback(${ev.id})">(${ev.feedback_count} ${ev.feedback_count === 1 ? 'review' : 'reviews'})</span>
            ` : `
              <span class="text-muted" style="font-size: 0.78rem;"><i class="fa-regular fa-star"></i> New Workshop</span>
            `}
          </div>

          <div class="event-details-list">
            <div class="detail-item">
              <i class="fa-regular fa-calendar"></i>
              <span>${escapeHtml(ev.date)} &bull; ${escapeHtml(ev.time)}</span>
            </div>
            <div class="detail-item">
              <i class="fa-solid fa-location-dot"></i>
              <span>${escapeHtml(ev.location)}</span>
            </div>
            <div class="detail-item">
              <i class="fa-solid fa-chalkboard-user"></i>
              <span>Instructor: <strong>${escapeHtml(ev.speaker)}</strong></span>
            </div>
          </div>

          <div class="event-capacity-gauge">
            <div class="gauge-header">
              <span>Enrollment: ${ev.registered_count} / ${ev.capacity}</span>
              <span><strong>${ev.seats_remaining}</strong> available ${ev.waitlist_count > 0 ? `<span style="color: #fbbf24; font-size: 0.78rem;">(${ev.waitlist_count} waitlisted)</span>` : ''}</span>
            </div>
            <div class="progress-track">
              <div class="progress-bar ${progressColor}" style="width: ${fillPercent}%"></div>
            </div>
          </div>
        </div>

        <div class="event-card-footer">
          ${actionButtonHtml}
          <div style="display: flex; gap: 6px;">
            <button class="btn btn-secondary btn-sm" onclick="viewEventAttendees(${ev.id})" title="View Attendees">
              <i class="fa-solid fa-users"></i>
            </button>
            ${isAdmin ? `
              <button class="btn btn-outline btn-sm" onclick="openEditEventModal(${ev.id})" title="Edit Event">
                <i class="fa-solid fa-pen-to-square"></i>
              </button>
              <button class="btn btn-icon delete-btn" onclick="confirmDeleteEvent(${ev.id})" title="Delete Event">
                <i class="fa-solid fa-trash-can"></i>
              </button>
            ` : ''}
          </div>
        </div>
      </div>
    `;
  }).join('');

  // Render Table View
  tableBody.innerHTML = state.events.map(ev => {
    const isFull = ev.is_full;
    return `
      <tr>
        <td>
          <div style="font-weight: 700; color: #fff;">${escapeHtml(ev.title)}</div>
          <span class="badge-category" style="font-size: 0.68rem; margin-top: 4px; display: inline-block;">${escapeHtml(ev.category)}</span>
        </td>
        <td>
          <div>${escapeHtml(ev.date)}</div>
          <div style="font-size: 0.76rem; color: var(--text-muted);">${escapeHtml(ev.time)}</div>
        </td>
        <td><strong>${escapeHtml(ev.speaker)}</strong></td>
        <td>${escapeHtml(ev.location)}</td>
        <td>
          <div>${ev.registered_count} / ${ev.capacity} (${ev.occupancy_rate}%)</div>
          <div style="font-size: 0.74rem; color: ${isFull ? 'var(--danger)' : 'var(--success)'};">
            ${isFull ? 'Full Capacity' : `${ev.seats_remaining} seats remaining`}
          </div>
        </td>
        <td>${Number(ev.price) === 0 ? '<span style="color: #38bdf8; font-weight: 700;">FREE</span>' : `$${Number(ev.price).toFixed(2)}`}</td>
        <td><span class="status-tag ${ev.status.toLowerCase()}">${escapeHtml(ev.status)}</span></td>
        <td>
          <div style="display: flex; gap: 6px;">
            ${isFull ? `
              <button class="btn btn-warning btn-sm" onclick="openWaitlistModal(${ev.id}, '${escapeHtml(ev.title)}')">
                <i class="fa-solid fa-clock-rotate-left"></i> Waitlist
              </button>
            ` : `
              <button class="btn btn-primary btn-sm" onclick="openQuickRegisterModal(${ev.id})" title="Register">
                <i class="fa-solid fa-user-plus"></i> Register
              </button>
            `}
            <button class="btn btn-secondary btn-sm" onclick="viewEventAttendees(${ev.id})" title="Attendees">
              <i class="fa-solid fa-users"></i>
            </button>
            ${isAdmin ? `
              <button class="btn btn-icon delete-btn" onclick="confirmDeleteEvent(${ev.id})" title="Delete">
                <i class="fa-solid fa-trash"></i>
              </button>
            ` : ''}
          </div>
        </td>
      </tr>
    `;
  }).join('');
}

// -------------------------------------------------------------
// UI Rendering - Registrations Management Tab (Admin)
// -------------------------------------------------------------

function renderRegistrationsTable() {
  const tbody = document.getElementById('registrations-table-body');
  if (!tbody) return;

  const isAdmin = state.currentUser && state.currentUser.role === 'admin';

  if (!state.registrations || state.registrations.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="8" style="text-align: center; padding: 40px; color: var(--text-muted);">
          <i class="fa-solid fa-user-slash" style="font-size: 2rem; margin-bottom: 8px; opacity: 0.5;"></i>
          <div>No registrations found.</div>
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = state.registrations.map(reg => {
    const initials = reg.attendee_name
      .split(' ')
      .map(n => n[0])
      .join('')
      .substring(0, 2)
      .toUpperCase();

    const isCheckedIn = reg.status === 'Checked-in';
    const isCancelled = reg.status === 'Cancelled';

    let statusHtml = `<span class="status-tag ${reg.status.toLowerCase()}">${escapeHtml(reg.status)}</span>`;

    let ticketClass = 'standard';
    if (reg.ticket_type === 'Student') ticketClass = 'student';
    if (reg.ticket_type === 'VIP') ticketClass = 'vip';

    const checkInBtnHtml = isCancelled
      ? `<button class="btn btn-sm btn-outline" disabled style="opacity: 0.5;">Cancelled</button>`
      : `<button class="btn btn-sm ${isCheckedIn ? 'btn-accent' : 'btn-outline'}" onclick="toggleCheckIn(${reg.id}, '${reg.status}')" title="${isCheckedIn ? 'Click to mark unconfirmed' : 'Click to Check-in attendee'}">
           <i class="fa-solid ${isCheckedIn ? 'fa-circle-check' : 'fa-qrcode'}"></i>
           ${isCheckedIn ? 'Checked-In' : 'Check-In'}
         </button>`;

    return `
      <tr>
        <td>
          <button class="btn btn-link btn-sm" onclick="showTicketModal('${escapeHtml(reg.ticket_code)}')" style="font-family: monospace; font-weight: 700;">
            <i class="fa-solid fa-qrcode"></i> ${escapeHtml(reg.ticket_code || 'TKT-PENDING')}
          </button>
        </td>
        <td>
          <div class="user-cell">
            <div class="user-avatar-sm">${initials}</div>
            <div>
              <div class="user-name">${escapeHtml(reg.attendee_name)}</div>
              <div class="user-email">${escapeHtml(reg.attendee_email)}</div>
            </div>
          </div>
        </td>
        <td>
          <div style="font-weight: 600; color: #fff;">${escapeHtml(reg.event_title)}</div>
          <div style="font-size: 0.75rem; color: var(--text-muted);">${escapeHtml(reg.event_date)}</div>
        </td>
        <td><span class="ticket-tag ${ticketClass}">${escapeHtml(reg.ticket_type)}</span></td>
        <td>${escapeHtml(reg.organization || 'Independent')}</td>
        <td>${statusHtml}</td>
        <td>${checkInBtnHtml}</td>
        <td>
          <div style="display: flex; gap: 6px;">
            ${!isCancelled ? `<button class="btn btn-icon" onclick="cancelRegistration(${reg.id})" title="Cancel Registration"><i class="fa-solid fa-ban"></i></button>` : ''}
            ${isAdmin ? `<button class="btn btn-icon delete-btn" onclick="confirmDeleteRegistration(${reg.id})" title="Delete Record"><i class="fa-solid fa-trash"></i></button>` : ''}
          </div>
        </td>
      </tr>
    `;
  }).join('');
}

// -------------------------------------------------------------
// UI Rendering - Student "My Tickets & Passes" Tab
// -------------------------------------------------------------

function renderMyTickets() {
  const container = document.getElementById('my-tickets-grid-container');
  if (!container) return;

  if (!state.currentUser) {
    container.innerHTML = `
      <div style="grid-column: 1/-1; text-align: center; padding: 60px 20px; color: var(--text-muted);">
        <i class="fa-solid fa-lock" style="font-size: 3rem; margin-bottom: 12px; opacity: 0.5;"></i>
        <h3>Please Sign In</h3>
        <p>Log in to view your digital QR tickets, workshop registrations, and admission passes.</p>
        <button class="btn btn-primary" style="margin-top: 16px;" onclick="openAuthModal('signin')">
          <i class="fa-solid fa-arrow-right-to-bracket"></i> Sign In to My Account
        </button>
      </div>
    `;
    return;
  }

  if (!state.myRegistrations || state.myRegistrations.length === 0) {
    container.innerHTML = `
      <div style="grid-column: 1/-1; text-align: center; padding: 60px 20px; color: var(--text-muted);">
        <i class="fa-solid fa-ticket-simple" style="font-size: 3rem; margin-bottom: 12px; opacity: 0.5;"></i>
        <h3>No Event Registrations Yet</h3>
        <p>You haven't reserved tickets for any upcoming events yet.</p>
        <button class="btn btn-primary" style="margin-top: 16px;" onclick="navigateToTab('events')">
          <i class="fa-solid fa-magnifying-glass"></i> Browse Available Workshops
        </button>
      </div>
    `;
    return;
  }

  container.innerHTML = state.myRegistrations.map(ticket => {
    const isCancelled = ticket.status === 'Cancelled';
    const isCheckedIn = ticket.status === 'Checked-in';

    let statusPill = `<span class="status-tag ${ticket.status.toLowerCase()}">${escapeHtml(ticket.status)}</span>`;

    return `
      <div class="my-ticket-card" style="${isCancelled ? 'opacity: 0.6;' : ''}">
        <div class="my-ticket-top">
          <div>
            <span class="badge-category">${escapeHtml(ticket.event_category || 'Workshop')}</span>
            <h3 style="color: #fff; font-size: 1.15rem; margin-top: 8px;">${escapeHtml(ticket.event_title)}</h3>
          </div>
          ${statusPill}
        </div>

        <div class="event-details-list" style="margin-bottom: 8px;">
          <div class="detail-item"><i class="fa-regular fa-calendar"></i> <span>${escapeHtml(ticket.event_date)} &bull; ${escapeHtml(ticket.event_time || 'TBD')}</span></div>
          <div class="detail-item"><i class="fa-solid fa-location-dot"></i> <span>${escapeHtml(ticket.event_location || 'Campus')}</span></div>
          <div class="detail-item"><i class="fa-solid fa-ticket"></i> <span>Ticket Code: <strong style="font-family: monospace; color: #38bdf8;">${escapeHtml(ticket.ticket_code)}</strong></span></div>
        </div>

        <div style="display: flex; gap: 8px; margin-top: auto; pt: 12px; border-top: 1px solid var(--border-color); flex-wrap: wrap;">
          <button class="btn btn-primary btn-sm" style="flex: 1; min-width: 140px;" onclick="showTicketModal('${escapeHtml(ticket.ticket_code)}')">
            <i class="fa-solid fa-qrcode"></i> View QR Pass
          </button>
          ${isCheckedIn ? `
            <a href="/api/certificates/${ticket.id}/download" class="btn btn-emerald btn-sm" download title="Download Completion Certificate">
              <i class="fa-solid fa-award"></i> Certificate (PDF)
            </a>
          ` : !isCancelled ? `
            <span class="badge-muted" title="Certificate unlocks after gate check-in"><i class="fa-solid fa-lock"></i> Cert Locked</span>
          ` : ''}
          ${(isCheckedIn || ticket.event_status === 'Completed') && !isCancelled ? `
            ${ticket.has_feedback ? `
              <span class="badge-feedback-submitted" title="Feedback Submitted"><i class="fa-solid fa-star text-warning"></i> Reviewed</span>
            ` : `
              <button class="btn btn-warning btn-sm" onclick="openFeedbackModal(${ticket.event_id}, '${escapeHtml(ticket.event_title)}', '${escapeHtml(ticket.attendee_name)}', '${escapeHtml(ticket.attendee_email)}')">
                <i class="fa-solid fa-star"></i> Leave Feedback
              </button>
            `}
          ` : ''}
          ${!isCancelled && !isCheckedIn ? `
            <button class="btn btn-outline btn-sm" onclick="openSwitchEventModal(${ticket.id}, ${ticket.event_id}, '${escapeHtml(ticket.event_title)}')" title="Switch to another workshop">
              <i class="fa-solid fa-arrow-right-arrow-left"></i> Switch Event
            </button>
            <button class="btn btn-outline btn-sm" onclick="cancelRegistration(${ticket.id})" title="Cancel & Release Seat">
              <i class="fa-solid fa-ban"></i> Cancel
            </button>
          ` : ''}
        </div>
      </div>
    `;
  }).join('');
}

// -------------------------------------------------------------
// UI Rendering - Student Certificates Tab
// -------------------------------------------------------------

function renderMyCertificates() {
  const container = document.getElementById('my-certificates-grid-container');
  if (!container) return;

  if (!state.currentUser) {
    container.innerHTML = `
      <div style="grid-column: 1/-1; text-align: center; padding: 60px 20px; color: var(--text-muted);">
        <i class="fa-solid fa-lock" style="font-size: 3rem; margin-bottom: 12px; opacity: 0.5;"></i>
        <h3>Please Sign In</h3>
        <p>Log in with your student account to view and download your earned certificates.</p>
        <button class="btn btn-primary" style="margin-top: 16px;" onclick="openAuthModal('signin')">
          <i class="fa-solid fa-arrow-right-to-bracket"></i> Sign In to Account
        </button>
      </div>
    `;
    return;
  }

  if (!state.myCertificates || state.myCertificates.length === 0) {
    container.innerHTML = `
      <div style="grid-column: 1/-1; text-align: center; padding: 60px 20px; color: var(--text-muted);">
        <i class="fa-solid fa-award" style="font-size: 3rem; margin-bottom: 12px; opacity: 0.5;"></i>
        <h3>No Certificates Earned Yet</h3>
        <p>Official certificates of completion are unlocked once you attend and check in to a registered workshop.</p>
        <button class="btn btn-primary" style="margin-top: 16px;" onclick="navigateToTab('my-registrations')">
          <i class="fa-solid fa-id-badge"></i> View My Registered Workshops
        </button>
      </div>
    `;
    return;
  }

  container.innerHTML = state.myCertificates.map(cert => {
    return `
      <div class="certificate-card">
        <span class="cert-corner-ribbon">OFFICIAL CREDENTIAL</span>
        <div class="cert-icon-seal">
          <i class="fa-solid fa-award"></i>
        </div>
        <div class="cert-title">${escapeHtml(cert.event_title)}</div>
        <div class="cert-meta">
          <span><i class="fa-regular fa-calendar"></i> ${escapeHtml(cert.event_date)}</span> &bull; 
          <span><i class="fa-solid fa-chalkboard-user"></i> ${escapeHtml(cert.event_speaker || 'Faculty')}</span>
        </div>
        <div class="cert-code-box">
          <span>CODE: ${escapeHtml(cert.certificate_code)}</span>
          <i class="fa-solid fa-shield-check" style="color: var(--success);" title="Cryptographically Verified"></i>
        </div>
        <div style="display: flex; gap: 8px;">
          <a href="/api/certificates/${cert.registration_id}/download" class="btn btn-emerald btn-sm btn-block" download>
            <i class="fa-solid fa-file-pdf"></i> Download Official Certificate (PDF)
          </a>
        </div>
      </div>
    `;
  }).join('');
}

// -------------------------------------------------------------
// Public Certificate Verification Form
// -------------------------------------------------------------

function initCertificateVerification() {
  const form = document.getElementById('form-verify-cert');
  const input = document.getElementById('verify-cert-input');
  const resultCard = document.getElementById('cert-result-card');

  form?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const code = input.value.trim();
    if (!code) return;

    try {
      const res = await fetch(`/api/certificates/verify/${encodeURIComponent(code)}`);
      const json = await res.json();

      resultCard.style.display = 'block';

      if (json.success && json.data.valid) {
        const d = json.data;
        resultCard.className = 'scan-result-card success';
        resultCard.innerHTML = `
          <div style="display: flex; align-items: flex-start; gap: 14px;">
            <i class="fa-solid fa-certificate" style="color: #f59e0b; font-size: 2.2rem; margin-top: 2px;"></i>
            <div style="flex: 1;">
              <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                <h3 style="color: #34d399; margin: 0;">OFFICIAL & VERIFIED CREDENTIAL</h3>
                <span style="font-family: monospace; font-weight: 700; color: #38bdf8;">${escapeHtml(d.certificate_code)}</span>
              </div>
              <div style="font-size: 1.15rem; font-weight: 800; color: #fff; margin-bottom: 4px;">Issued to: ${escapeHtml(d.attendee_name)}</div>
              <div style="color: var(--text-secondary); font-size: 0.9rem; margin-bottom: 4px;">Workshop: <strong>${escapeHtml(d.event_title)}</strong> (${escapeHtml(d.event_category)})</div>
              <div style="color: var(--text-muted); font-size: 0.8rem;">Conducted on: ${escapeHtml(d.event_date)} &bull; Authenticated by EventPulse Academic Affairs</div>
            </div>
          </div>
        `;
        showToast('Certificate verified successfully!', 'success');
      } else {
        resultCard.className = 'scan-result-card error';
        resultCard.innerHTML = `
          <div style="display: flex; align-items: center; gap: 12px;">
            <i class="fa-solid fa-circle-xmark" style="color: var(--danger); font-size: 2rem;"></i>
            <div>
              <h3 style="color: #f87171; margin-bottom: 4px;">VERIFICATION FAILED</h3>
              <div style="color: #fff; font-size: 0.95rem;">${escapeHtml(json.data?.error || json.error || 'Invalid Certificate ID.')}</div>
            </div>
          </div>
        `;
        showToast('Certificate code not found.', 'error');
      }
    } catch (err) {
      showToast('Error verifying certificate.', 'error');
    }
  });
}

// -------------------------------------------------------------
// Digital Ticket Modal & QR Code Preview
// -------------------------------------------------------------

async function showTicketModal(ticketCode) {
  try {
    const res = await fetch(`/api/tickets/${ticketCode}`);
    const json = await res.json();
    if (!json.success || !json.data.valid) {
      showToast(json.data?.error || 'Ticket not found.', 'error');
      return;
    }

    const tkt = json.data.ticket;
    const qrSrc = tkt.qr_code_path || `/qrcodes/${tkt.ticket_code}.png`;

    const body = document.getElementById('modal-ticket-body');
    body.innerHTML = `
      <div class="digital-ticket-card">
        <div class="ticket-header-strip">
          <div>
            <h4>EventPulse Admission Pass</h4>
            <span style="font-size: 0.75rem; opacity: 0.85;">Official Verification Token</span>
          </div>
          <span class="ticket-badge-pill">${escapeHtml(tkt.ticket_type)} Pass</span>
        </div>

        <div class="ticket-content">
          <div class="ticket-event-title">${escapeHtml(tkt.event_title)}</div>
          
          <div class="ticket-grid">
            <div class="ticket-field">
              <span class="ticket-field-label">Attendee Name</span>
              <span class="ticket-field-val">${escapeHtml(tkt.attendee_name)}</span>
            </div>
            <div class="ticket-field">
              <span class="ticket-field-label">Admission Status</span>
              <span class="ticket-field-val">${escapeHtml(tkt.status)}</span>
            </div>
            <div class="ticket-field">
              <span class="ticket-field-label">Date & Time</span>
              <span class="ticket-field-val">${escapeHtml(tkt.event_date)} &bull; ${escapeHtml(tkt.event_time || '')}</span>
            </div>
            <div class="ticket-field">
              <span class="ticket-field-label">Venue / Room</span>
              <span class="ticket-field-val">${escapeHtml(tkt.event_location || 'Campus')}</span>
            </div>
          </div>

          <div class="ticket-qr-container">
            <img class="ticket-qr-img" src="${qrSrc}" alt="Ticket QR Code" onerror="this.src='https://api.qrserver.com/v1/create-qr-code/?size=150x150&data=TICKET:${tkt.ticket_code}'">
            <div class="ticket-code-str">${escapeHtml(tkt.ticket_code)}</div>
            <span style="font-size: 0.72rem; color: #64748b; margin-top: 4px;">Scan at venue entrance for check-in</span>
          </div>
        </div>
      </div>
    `;

    openModal('modal-ticket');
  } catch (err) {
    showToast('Failed to load digital ticket details.', 'error');
  }
}

// -------------------------------------------------------------
// QR Scanner / Gate Check-In Station (Admin)
// -------------------------------------------------------------

function initScannerStation() {
  const form = document.getElementById('form-scan-ticket');
  const input = document.getElementById('scan-ticket-input');
  const resultCard = document.getElementById('scan-result-card');

  form?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const code = input.value.trim();
    if (!code) return;

    try {
      const res = await fetch('/api/tickets/scan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticket_code: code })
      });
      const json = await res.json();

      resultCard.style.display = 'block';

      if (json.success) {
        const d = json.data;
        resultCard.className = 'scan-result-card success';
        resultCard.innerHTML = `
          <div style="display: flex; align-items: center; gap: 12px;">
            <i class="fa-solid fa-circle-check" style="color: var(--success); font-size: 2rem;"></i>
            <div>
              <h3 style="color: #34d399; margin-bottom: 4px;">CHECK-IN VERIFIED</h3>
              <div style="font-size: 1.05rem; font-weight: 700; color: #fff;">${escapeHtml(d.attendee_name)}</div>
              <div style="color: var(--text-secondary); font-size: 0.85rem;">Workshop: ${escapeHtml(d.event_title)} &bull; Pass: ${escapeHtml(d.ticket_type)}</div>
              <div style="font-size: 0.75rem; color: var(--text-muted); margin-top: 4px;">Verified at: Just now &bull; Code: ${escapeHtml(d.ticket_code)}</div>
            </div>
          </div>
        `;
        showToast(`Check-in verified for ${d.attendee_name}!`, 'success');
        input.value = '';
        await loadAllData();
      } else {
        const isDuplicate = json.error && json.error.toLowerCase().includes('duplicate');
        resultCard.className = `scan-result-card ${isDuplicate ? 'duplicate' : 'error'}`;
        resultCard.innerHTML = `
          <div style="display: flex; align-items: center; gap: 12px;">
            <i class="fa-solid ${isDuplicate ? 'fa-triangle-exclamation' : 'fa-circle-xmark'}" style="color: ${isDuplicate ? 'var(--warning)' : 'var(--danger)'}; font-size: 2rem;"></i>
            <div>
              <h3 style="color: ${isDuplicate ? '#fbbf24' : '#f87171'}; margin-bottom: 4px;">${isDuplicate ? 'DUPLICATE TICKET WARNING' : 'INVALID TICKET'}</h3>
              <div style="color: #fff; font-size: 0.95rem;">${escapeHtml(json.error)}</div>
            </div>
          </div>
        `;
        showToast(json.error, 'error');
      }
    } catch (err) {
      showToast('Scan request error. Please try again.', 'error');
    }
  });
}

// -------------------------------------------------------------
// Waitlist Modal & Workflow
// -------------------------------------------------------------

function openWaitlistModal(eventId, eventTitle) {
  document.getElementById('waitlist-event-id').value = eventId;
  document.getElementById('waitlist-event-title').value = eventTitle;

  if (state.currentUser) {
    document.getElementById('waitlist-name').value = state.currentUser.name;
    document.getElementById('waitlist-email').value = state.currentUser.email;
  }
  openModal('modal-waitlist');
}

function initWaitlistForm() {
  document.getElementById('form-waitlist')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const eventId = document.getElementById('waitlist-event-id').value;
    const name = document.getElementById('waitlist-name').value.trim();
    const email = document.getElementById('waitlist-email').value.trim();
    const phone = document.getElementById('waitlist-phone').value.trim();

    try {
      const res = await fetch('/api/waitlist', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          event_id: Number(eventId),
          attendee_name: name,
          attendee_email: email,
          attendee_phone: phone
        })
      });
      const json = await res.json();
      if (!json.success) throw new Error(json.error);

      showToast(json.message, 'success');
      closeModal('modal-waitlist');
      document.getElementById('form-waitlist').reset();
      await loadAllData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}

// -------------------------------------------------------------
// Dropdown Population & Helpers
// -------------------------------------------------------------

function populateEventDropdowns() {
  const portalSelect = document.getElementById('portal-event-select');
  const quickRegSelect = document.getElementById('quick-reg-event-select');
  const regsFilterSelect = document.getElementById('regs-event-filter');

  const upcomingEvents = state.events.filter(e => e.status !== 'Cancelled');

  const regOptions = upcomingEvents.map(e => {
    const fullText = e.is_full ? ' (FULL - Join Waitlist)' : ` (${e.seats_remaining} seats left)`;
    return `<option value="${e.id}">${escapeHtml(e.title)}${fullText}</option>`;
  }).join('');

  if (portalSelect) {
    const prevVal = portalSelect.value;
    portalSelect.innerHTML = '<option value="">-- Choose an Event --</option>' + regOptions;
    if (prevVal) portalSelect.value = prevVal;
  }

  if (quickRegSelect) {
    quickRegSelect.innerHTML = '<option value="">-- Choose an Event --</option>' + regOptions;
  }

  if (regsFilterSelect) {
    const prevFilter = regsFilterSelect.value;
    const filterOptions = state.events.map(e => `<option value="${e.id}">${escapeHtml(e.title)}</option>`).join('');
    regsFilterSelect.innerHTML = '<option value="">All Events</option>' + filterOptions;
    if (prevFilter) regsFilterSelect.value = prevFilter;
  }
}

// -------------------------------------------------------------
// Navigation & Tab Switching
// -------------------------------------------------------------

function initNavigation() {
  const navButtons = document.querySelectorAll('.nav-item');
  navButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const targetTab = btn.getAttribute('data-tab');
      navigateToTab(targetTab);
    });
  });

  const mobileToggle = document.getElementById('mobile-toggle');
  const sidebar = document.getElementById('sidebar');
  if (mobileToggle && sidebar) {
    mobileToggle.addEventListener('click', () => {
      sidebar.classList.toggle('mobile-open');
    });
  }
}

function navigateToTab(tabId) {
  state.activeTab = tabId;

  document.querySelectorAll('.nav-item').forEach(btn => {
    btn.classList.toggle('active', btn.getAttribute('data-tab') === tabId);
  });

  document.querySelectorAll('.tab-content').forEach(section => {
    section.classList.toggle('active', section.id === `tab-${tabId}`);
  });

  const titleEl = document.getElementById('page-title');
  const subtitleEl = document.getElementById('page-subtitle');

  if (tabId === 'overview') {
    titleEl.textContent = 'Dashboard Overview';
    subtitleEl.textContent = 'Real-time metrics, attendee engagement, and event performance';
  } else if (tabId === 'events') {
    titleEl.textContent = 'Events & Workshops';
    subtitleEl.textContent = 'Browse, organize, schedule, and track workshop enrollments';
  } else if (tabId === 'registrations') {
    titleEl.textContent = 'Participant Manifest';
    subtitleEl.textContent = 'Manage attendee manifests, verify credentials, and process check-ins';
  } else if (tabId === 'my-registrations') {
    titleEl.textContent = 'My Tickets & Digital Passes';
    subtitleEl.textContent = 'View your active admissions, QR codes, and registration history';
  } else if (tabId === 'scanner') {
    titleEl.textContent = 'QR Attendance Station';
    subtitleEl.textContent = 'Real-time ticket scanning, duplicate prevention, and gate attendance';
  } else if (tabId === 'portal') {
    titleEl.textContent = 'Attendee Booking Portal';
    subtitleEl.textContent = 'Direct participant enrollment and seat reservation experience';
  } else if (tabId === 'certificates') {
    titleEl.textContent = 'Earned Workshop Certificates';
    subtitleEl.textContent = 'Verified academic credentials and certificates of completion';
  } else if (tabId === 'verify-credential') {
    titleEl.textContent = 'Certificate Verification Portal';
    subtitleEl.textContent = 'Real-time validation for official EventPulse workshop credentials';
  } else if (tabId === 'calendar') {
    titleEl.textContent = 'Interactive Event Calendar';
    subtitleEl.textContent = 'Schedule of upcoming university workshops, masterclasses, and sessions';
    renderCalendar();
  } else if (tabId === 'recommendations') {
    titleEl.textContent = 'Recommended For You';
    subtitleEl.textContent = 'Personalized workshop suggestions based on your interests and past history';
    loadRecommendations();
  } else if (tabId === 'feedback-admin') {
    titleEl.textContent = 'Workshop Feedback & Quality Analytics';
    subtitleEl.textContent = 'Attendee evaluations, workshop satisfaction metrics, and verified feedback';
    loadAdminFeedback();
  }

  document.getElementById('sidebar')?.classList.remove('mobile-open');
}

// -------------------------------------------------------------
// Smart Event Switching Modal & Controller
// -------------------------------------------------------------

function openSwitchEventModal(regId, sourceEventId, sourceEventTitle) {
  const modal = document.getElementById('modal-switch-event');
  if (!modal) return;

  const reg = state.myRegistrations?.find(r => r.id === regId);
  document.getElementById('switch-reg-id').value = regId;
  document.getElementById('switch-source-event-id').value = sourceEventId;
  document.getElementById('switch-source-title').textContent = sourceEventTitle || 'Current Workshop';
  document.getElementById('switch-source-meta').textContent = reg ? `${reg.event_date} • ${reg.event_time || ''} • Code: ${reg.ticket_code}` : '';

  const select = document.getElementById('switch-target-event-select');
  select.innerHTML = '<option value="">-- Choose an Available Workshop --</option>';

  const preview = document.getElementById('switch-target-preview');
  preview.style.display = 'none';

  // Filter other upcoming/available events
  const otherEvents = (state.events || []).filter(e => e.id !== sourceEventId && e.status !== 'Cancelled');
  
  if (otherEvents.length === 0) {
    select.innerHTML += '<option disabled>No alternative workshops available at this time.</option>';
  } else {
    otherEvents.forEach(e => {
      const isFull = e.seats_remaining <= 0 || e.is_full;
      const statusText = isFull ? '[FULL - Waitlist Only]' : `(${e.seats_remaining} seats left)`;
      const opt = document.createElement('option');
      opt.value = e.id;
      opt.textContent = `${e.title} — ${e.date} ${statusText}`;
      if (isFull) {
        opt.disabled = true;
        opt.style.color = '#ef4444';
      }
      select.appendChild(opt);
    });
  }

  modal.classList.add('active');
}

function handleSwitchTargetSelection() {
  const select = document.getElementById('switch-target-event-select');
  const preview = document.getElementById('switch-target-preview');
  const targetId = Number(select.value);

  if (!targetId) {
    preview.style.display = 'none';
    return;
  }

  const ev = (state.events || []).find(e => e.id === targetId);
  if (!ev) return;

  preview.style.display = 'block';
  const badge = document.getElementById('switch-target-status-badge');
  const capText = document.getElementById('switch-target-capacity-text');
  const permitsBadge = document.getElementById('switch-target-permits-badge');

  badge.className = `badge-availability ${ev.availability_status ? ev.availability_status.toLowerCase().replace(' ', '-') : 'available'}`;
  badge.textContent = ev.availability_status || 'Available';
  capText.textContent = `${ev.registered_count} / ${ev.capacity} enrolled (${ev.seats_remaining} seats remaining)`;
  permitsBadge.textContent = `Semaphore: ${ev.semaphore_permits ?? ev.seats_remaining} permits`;
}

async function submitEventSwitch(e) {
  e.preventDefault();
  const regId = document.getElementById('switch-reg-id').value;
  const targetEventId = Number(document.getElementById('switch-target-event-select').value);

  if (!regId || !targetEventId) {
    showToast('Please select a destination workshop.', 'warning');
    return;
  }

  const btn = document.getElementById('btn-confirm-switch');
  const originalHtml = btn.innerHTML;
  btn.disabled = true;
  btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Switching...';

  try {
    const res = await fetch(`/api/registrations/${regId}/switch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target_event_id: targetEventId })
    });
    const json = await res.json();

    if (res.ok && json.success) {
      showToast(json.message || 'Workshop switched successfully!', 'success');
      document.getElementById('modal-switch-event').classList.remove('active');
      // Refresh events and my tickets
      await loadEvents();
      await loadMyRegistrations();
      if (json.data && json.data.new_registration) {
        showTicketModal(json.data.new_registration.ticket_code);
      }
    } else {
      showToast(json.error || 'Failed to switch workshop.', 'error');
    }
  } catch (err) {
    showToast('Network error while switching workshop.', 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = originalHtml;
  }
}

// -------------------------------------------------------------
// Event Listeners & Actions
// -------------------------------------------------------------

function initEventListeners() {
  initScannerStation();
  initWaitlistForm();

  // Smart Event Switching Modal Listeners
  document.getElementById('form-switch-event')?.addEventListener('submit', submitEventSwitch);
  document.getElementById('switch-target-event-select')?.addEventListener('change', handleSwitchTargetSelection);

  // In-App Notification Center Trigger
  document.getElementById('btn-open-notifications')?.addEventListener('click', openNotificationsModal);

  // Reseed Demo Data (Admin)
  document.getElementById('btn-reseed-demo')?.addEventListener('click', async () => {
    if (!confirm('Reset database to default sample events and registrations?')) return;
    try {
      const res = await fetch('/api/reset-demo', { method: 'POST' });
      const json = await res.json();
      if (json.success) {
        showToast('Sample data reset successfully!', 'success');
        await loadAllData();
      }
    } catch (err) {
      showToast('Error resetting demo data.', 'error');
    }
  });

  // Export CSV (Admin)
  const handleExport = () => {
    window.location.href = '/api/registrations/export';
    showToast('Downloading registrations CSV...', 'info');
  };
  document.getElementById('btn-export-csv')?.addEventListener('click', handleExport);
  document.getElementById('btn-export-csv-2')?.addEventListener('click', handleExport);

  // View Mode Toggles (Grid vs Table)
  const gridBtn = document.getElementById('view-grid-btn');
  const tableBtn = document.getElementById('view-table-btn');
  const gridView = document.getElementById('events-grid-view');
  const tableView = document.getElementById('events-table-view');

  gridBtn?.addEventListener('click', () => {
    gridBtn.classList.add('active');
    tableBtn.classList.remove('active');
    gridView.style.display = 'grid';
    tableView.style.display = 'none';
  });

  tableBtn?.addEventListener('click', () => {
    tableBtn.classList.add('active');
    gridBtn.classList.remove('active');
    gridView.style.display = 'none';
    tableView.style.display = 'block';
  });

  // Filters for Events
  document.getElementById('events-category-filter')?.addEventListener('change', loadEvents);
  document.getElementById('events-status-filter')?.addEventListener('change', loadEvents);
  document.getElementById('events-search-input')?.addEventListener('input', debounce(loadEvents, 300));

  // Filters for Registrations
  document.getElementById('regs-event-filter')?.addEventListener('change', loadRegistrations);
  document.getElementById('regs-status-filter')?.addEventListener('change', loadRegistrations);
  document.getElementById('regs-search-input')?.addEventListener('input', debounce(loadRegistrations, 300));

  // Portal Event Selection Preview
  const portalSelect = document.getElementById('portal-event-select');
  portalSelect?.addEventListener('change', () => {
    const selectedId = Number(portalSelect.value);
    const ev = state.events.find(e => e.id === selectedId);
    renderPortalPreview(ev);
  });

  // Portal Form Submission
  document.getElementById('portal-registration-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const eventId = document.getElementById('portal-event-select').value;
    const name = document.getElementById('portal-attendee-name').value.trim();
    const email = document.getElementById('portal-attendee-email').value.trim();
    const phone = document.getElementById('portal-attendee-phone').value.trim();
    const org = document.getElementById('portal-attendee-org').value.trim();
    const ticketType = document.getElementById('portal-ticket-type').value;

    const payload = {
      event_id: Number(eventId),
      attendee_name: name,
      attendee_email: email,
      attendee_phone: phone,
      organization: org,
      ticket_type: ticketType
    };

    try {
      const res = await fetch('/api/registrations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const json = await res.json();
      if (!json.success) throw new Error(json.error);

      showToast(`Registration confirmed! Ticket: ${json.data.ticket_code}`, 'success');
      document.getElementById('portal-registration-form').reset();
      renderPortalPreview(null);
      await loadAllData();
      showTicketModal(json.data.ticket_code);
    } catch (err) {
      showToast(err.message, 'error');
    }
  });

  // Quick Register Form Submission
  document.getElementById('form-quick-register')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const eventId = document.getElementById('quick-reg-event-select').value;
    const name = document.getElementById('quick-reg-name').value.trim();
    const email = document.getElementById('quick-reg-email').value.trim();
    const phone = document.getElementById('quick-reg-phone').value.trim();
    const org = document.getElementById('quick-reg-org').value.trim();
    const ticketType = document.getElementById('quick-reg-ticket').value;

    try {
      const res = await fetch('/api/registrations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          event_id: Number(eventId),
          attendee_name: name,
          attendee_email: email,
          attendee_phone: phone,
          organization: org,
          ticket_type: ticketType
        })
      });
      const json = await res.json();
      if (!json.success) throw new Error(json.error);

      showToast(`Successfully registered ${name}!`, 'success');
      closeModal('modal-register');
      document.getElementById('form-quick-register').reset();
      await loadAllData();
      showTicketModal(json.data.ticket_code);
    } catch (err) {
      showToast(err.message, 'error');
    }
  });

  // Create / Edit Event Form Submission (Admin)
  document.getElementById('form-event')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const eventId = document.getElementById('event-form-id').value;
    const payload = {
      title: document.getElementById('event-title-input').value.trim(),
      category: document.getElementById('event-category-input').value,
      speaker: document.getElementById('event-speaker-input').value.trim(),
      date: document.getElementById('event-date-input').value,
      time: document.getElementById('event-time-input').value.trim(),
      location: document.getElementById('event-location-input').value.trim(),
      capacity: parseInt(document.getElementById('event-capacity-input').value, 10),
      price: parseFloat(document.getElementById('event-price-input').value || 0),
      status: document.getElementById('event-status-input').value,
      image_url: document.getElementById('event-image-input').value.trim(),
      description: document.getElementById('event-desc-input').value.trim()
    };

    const isEdit = Boolean(eventId);
    const url = isEdit ? `/api/events/${eventId}` : '/api/events';
    const method = isEdit ? 'PUT' : 'POST';

    try {
      const res = await fetch(url, {
        method: method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const json = await res.json();
      if (!json.success) throw new Error(json.error);

      showToast(isEdit ? 'Event updated successfully!' : 'Event created successfully!', 'success');
      closeModal('modal-event');
      document.getElementById('form-event').reset();
      await loadAllData();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}

function renderPortalPreview(ev) {
  const previewContainer = document.getElementById('portal-event-preview');
  const submitContainer = document.getElementById('portal-submit-container');
  if (!previewContainer) return;

  if (!ev) {
    previewContainer.innerHTML = `
      <div class="preview-empty">
        <i class="fa-solid fa-calendar-arrow-down"></i>
        <h4>No Event Selected</h4>
        <p>Select an event from the form dropdown to view details, speaker info, schedule, and venue.</p>
      </div>
    `;
    if (submitContainer) {
      submitContainer.innerHTML = `
        <button type="submit" class="btn btn-primary btn-lg btn-block" id="portal-submit-btn">
          <i class="fa-solid fa-circle-check"></i> Complete Registration
        </button>
      `;
    }
    return;
  }

  const fillPercent = Math.min(100, ev.occupancy_rate || 0);
  const bannerImg = ev.image_url || 'https://images.unsplash.com/photo-1540575467063-178a50c2df87?w=800&auto=format&fit=crop&q=80';
  const priceDisplay = Number(ev.price) === 0 ? 'FREE ADMISSION' : `$${Number(ev.price).toFixed(2)}`;

  previewContainer.innerHTML = `
    <div style="border-radius: var(--radius-md); overflow: hidden; margin-bottom: 16px; height: 180px; background: url('${escapeHtml(bannerImg)}') center/cover;">
      <div style="background: rgba(15, 23, 42, 0.6); width: 100%; height: 100%; padding: 14px; display: flex; align-items: flex-end;">
        <span class="badge-category">${escapeHtml(ev.category)}</span>
      </div>
    </div>
    <h3 style="color: #fff; font-size: 1.25rem; font-weight: 700; margin-bottom: 6px;">${escapeHtml(ev.title)}</h3>
    <p style="color: var(--text-muted); font-size: 0.85rem; margin-bottom: 14px;">${escapeHtml(ev.description || 'No description.')}</p>
    
    <div class="event-details-list" style="margin-bottom: 16px;">
      <div class="detail-item"><i class="fa-regular fa-calendar"></i> <span>${escapeHtml(ev.date)} &bull; ${escapeHtml(ev.time)}</span></div>
      <div class="detail-item"><i class="fa-solid fa-location-dot"></i> <span>${escapeHtml(ev.location)}</span></div>
      <div class="detail-item"><i class="fa-solid fa-user-tie"></i> <span>Instructor: <strong>${escapeHtml(ev.speaker)}</strong></span></div>
      <div class="detail-item"><i class="fa-solid fa-ticket"></i> <span>Pricing: <strong>${priceDisplay}</strong></span></div>
    </div>

    <div class="event-capacity-gauge">
      <div class="gauge-header">
        <span>Capacity: ${ev.registered_count} / ${ev.capacity}</span>
        <span>${ev.is_full ? '<strong style="color: var(--danger);">SOLD OUT</strong>' : `${ev.seats_remaining} seats remaining`}</span>
      </div>
      <div class="progress-track">
        <div class="progress-bar ${ev.is_full ? 'red' : 'green'}" style="width: ${fillPercent}%"></div>
      </div>
    </div>
  `;

  if (submitContainer) {
    if (ev.is_full) {
      submitContainer.innerHTML = `
        <button type="button" class="btn btn-warning btn-lg btn-block" onclick="openWaitlistModal(${ev.id}, '${escapeHtml(ev.title)}')">
          <i class="fa-solid fa-clock-rotate-left"></i> Workshop is Full &bull; Join Waiting List
        </button>
      `;
    } else {
      submitContainer.innerHTML = `
        <button type="submit" class="btn btn-primary btn-lg btn-block" id="portal-submit-btn">
          <i class="fa-solid fa-circle-check"></i> Complete Registration
        </button>
      `;
    }
  }
}

// -------------------------------------------------------------
// Check-In and Status Actions
// -------------------------------------------------------------

async function toggleCheckIn(regId, currentStatus) {
  const newStatus = currentStatus === 'Checked-in' ? 'Confirmed' : 'Checked-in';
  try {
    const res = await fetch(`/api/registrations/${regId}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: newStatus })
    });
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    showToast(json.message, 'success');
    await loadAllData();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function cancelRegistration(regId) {
  if (!confirm('Are you sure you want to cancel this registration? The seat will be automatically offered to the waiting list.')) return;
  try {
    const res = await fetch(`/api/registrations/${regId}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: 'Cancelled' })
    });
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    showToast(json.message, 'info');
    await loadAllData();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function confirmDeleteRegistration(regId) {
  if (!confirm('Permanently delete this registration record?')) return;
  try {
    const res = await fetch(`/api/registrations/${regId}`, { method: 'DELETE' });
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    showToast('Registration deleted permanently.', 'info');
    await loadAllData();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function confirmDeleteEvent(eventId) {
  if (!confirm('Are you sure you want to delete this event? All associated registrations and waitlists will also be removed.')) return;
  try {
    const res = await fetch(`/api/events/${eventId}`, { method: 'DELETE' });
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    showToast('Event deleted successfully.', 'info');
    await loadAllData();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// -------------------------------------------------------------
// Modals Handling
// -------------------------------------------------------------

function initModals() {
  document.getElementById('btn-open-create-event')?.addEventListener('click', openCreateEventModal);
  document.getElementById('btn-open-register-modal')?.addEventListener('click', () => openQuickRegisterModal());

  document.querySelectorAll('[data-close]').forEach(btn => {
    btn.addEventListener('click', () => {
      const modalId = btn.getAttribute('data-close');
      closeModal(modalId);
    });
  });

  document.querySelectorAll('.modal-overlay').forEach(overlay => {
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) {
        overlay.classList.remove('active');
      }
    });
  });
}

function openModal(id) {
  const modal = document.getElementById(id);
  if (modal) modal.classList.add('active');
}

function closeModal(id) {
  const modal = document.getElementById(id);
  if (modal) modal.classList.remove('active');
}

function openCreateEventModal() {
  document.getElementById('modal-event-title').innerHTML = '<i class="fa-solid fa-calendar-plus"></i> Create New Event';
  document.getElementById('event-form-id').value = '';
  document.getElementById('form-event').reset();
  document.getElementById('event-price-input').value = '0.00';
  document.getElementById('event-capacity-input').value = '30';
  openModal('modal-event');
}

function openEditEventModal(eventId) {
  const ev = state.events.find(e => e.id === eventId);
  if (!ev) return;

  document.getElementById('modal-event-title').innerHTML = '<i class="fa-solid fa-pen-to-square"></i> Edit Workshop Event';
  document.getElementById('event-form-id').value = ev.id;
  document.getElementById('event-title-input').value = ev.title;
  document.getElementById('event-category-input').value = ev.category;
  document.getElementById('event-speaker-input').value = ev.speaker;
  document.getElementById('event-date-input').value = ev.date;
  document.getElementById('event-time-input').value = ev.time;
  document.getElementById('event-location-input').value = ev.location;
  document.getElementById('event-capacity-input').value = ev.capacity;
  document.getElementById('event-price-input').value = Number(ev.price).toFixed(2);
  document.getElementById('event-status-input').value = ev.status;
  document.getElementById('event-image-input').value = ev.image_url || '';
  document.getElementById('event-desc-input').value = ev.description || '';

  openModal('modal-event');
}

function openQuickRegisterModal(preselectEventId = null) {
  const select = document.getElementById('quick-reg-event-select');
  if (select && preselectEventId) {
    select.value = preselectEventId;
  }
  if (state.currentUser) {
    document.getElementById('quick-reg-name').value = state.currentUser.name;
    document.getElementById('quick-reg-email').value = state.currentUser.email;
    if (state.currentUser.organization) {
      document.getElementById('quick-reg-org').value = state.currentUser.organization;
    }
  }
  openModal('modal-register');
}

async function viewEventAttendees(eventId) {
  try {
    const res = await fetch(`/api/events/${eventId}`);
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    const ev = json.data;
    document.getElementById('modal-attendees-event-title').textContent = ev.title;
    document.getElementById('modal-attendees-event-meta').textContent = 
      `${ev.category} &bull; ${ev.date} &bull; ${ev.attendees.length} / ${ev.capacity} Attendees registered &bull; ${ev.waitlist_count || 0} Waiting`;

    const tbody = document.getElementById('modal-attendees-tbody');
    if (!ev.attendees || ev.attendees.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; padding: 20px;">No attendees registered yet for this event.</td></tr>';
    } else {
      tbody.innerHTML = ev.attendees.map(a => {
        const isCheckedIn = a.status === 'Checked-in';
        return `
          <tr>
            <td><strong>${escapeHtml(a.attendee_name)}</strong></td>
            <td>${escapeHtml(a.attendee_email)}</td>
            <td><span class="ticket-tag ${a.ticket_type.toLowerCase()}">${escapeHtml(a.ticket_type)}</span></td>
            <td><code style="color: #38bdf8;">${escapeHtml(a.ticket_code || 'N/A')}</code></td>
            <td><span class="status-tag ${a.status.toLowerCase()}">${escapeHtml(a.status)}</span></td>
            <td>
              <button class="btn btn-sm ${isCheckedIn ? 'btn-accent' : 'btn-outline'}" onclick="toggleCheckIn(${a.id}, '${a.status}')">
                <i class="fa-solid ${isCheckedIn ? 'fa-check' : 'fa-qrcode'}"></i>
                ${isCheckedIn ? 'Checked-In' : 'Check-In'}
              </button>
            </td>
          </tr>
        `;
      }).join('');
    }

    openModal('modal-attendees');
  } catch (err) {
    showToast('Failed to load event attendees.', 'error');
  }
}

// -------------------------------------------------------------
// Toast Alerts
// -------------------------------------------------------------

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;

  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;

  let icon = 'fa-info-circle';
  if (type === 'success') icon = 'fa-circle-check';
  if (type === 'error') icon = 'fa-circle-exclamation';

  toast.innerHTML = `
    <i class="fa-solid ${icon} toast-icon"></i>
    <div class="toast-msg">${escapeHtml(message)}</div>
  `;

  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(100%)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

// -------------------------------------------------------------
// Utility Helpers
// -------------------------------------------------------------

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatDateTime(dtStr) {
  if (!dtStr) return 'Recently';
  try {
    const d = new Date(dtStr);
    return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  } catch {
    return dtStr;
  }
}

function debounce(fn, delay) {
  let timer = null;
  return function (...args) {
    clearTimeout(timer);
    timer = setTimeout(() => fn.apply(this, args), delay);
  };
}

// -------------------------------------------------------------
// Phase 4: Event Feedback & Ratings Frontend Controller
// -------------------------------------------------------------

let currentRatingValue = 5;

function initFeedbackSystem() {
  const container = document.getElementById('star-rating-container');
  const ratingLabel = document.getElementById('star-rating-label');
  const ratingInput = document.getElementById('feedback-rating-value');
  if (!container) return;

  const stars = container.querySelectorAll('i');
  const ratingTexts = {
    1: '1 Star - Needs Improvement',
    2: '2 Stars - Fair',
    3: '3 Stars - Good Session',
    4: '4 Stars - Very Good Workshop',
    5: '5 Stars - Excellent & Inspiring!'
  };

  stars.forEach(star => {
    star.addEventListener('mouseenter', () => {
      const r = Number(star.getAttribute('data-rating'));
      stars.forEach(s => {
        s.classList.toggle('hover', Number(s.getAttribute('data-rating')) <= r);
      });
      if (ratingLabel) ratingLabel.textContent = ratingTexts[r] || `${r} Stars`;
    });

    star.addEventListener('mouseleave', () => {
      stars.forEach(s => s.classList.remove('hover'));
      if (ratingLabel) ratingLabel.textContent = ratingTexts[currentRatingValue] || `${currentRatingValue} Stars`;
    });

    star.addEventListener('click', () => {
      currentRatingValue = Number(star.getAttribute('data-rating'));
      if (ratingInput) ratingInput.value = currentRatingValue;
      stars.forEach(s => {
        s.classList.toggle('active', Number(s.getAttribute('data-rating')) <= currentRatingValue);
      });
      if (ratingLabel) ratingLabel.textContent = ratingTexts[currentRatingValue];
    });
  });

  // Submit Feedback Form Handler
  document.getElementById('form-feedback')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const eventId = document.getElementById('feedback-event-id').value;
    const attendeeEmail = document.getElementById('feedback-attendee-email').value;
    const attendeeName = document.getElementById('feedback-attendee-name').value;
    const rating = document.getElementById('feedback-rating-value').value;
    const comment = document.getElementById('feedback-comment').value.trim();

    try {
      const res = await fetch(`/api/events/${eventId}/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          attendee_email: attendeeEmail,
          attendee_name: attendeeName,
          rating: Number(rating),
          comment: comment
        })
      });
      const json = await res.json();
      if (!json.success) throw new Error(json.error);

      showToast('Thank you! Your feedback has been recorded successfully.', 'success');
      closeModal('modal-feedback');
      await loadEvents();
      await loadMyRegistrations();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
}

function openFeedbackModal(eventId, eventTitle, attendeeName, attendeeEmail) {
  document.getElementById('feedback-event-id').value = eventId;
  document.getElementById('feedback-event-title').textContent = eventTitle;
  document.getElementById('feedback-attendee-name').value = attendeeName || (state.currentUser ? state.currentUser.name : '');
  document.getElementById('feedback-attendee-email').value = attendeeEmail || (state.currentUser ? state.currentUser.email : '');
  document.getElementById('feedback-comment').value = '';
  currentRatingValue = 5;
  document.getElementById('feedback-rating-value').value = 5;

  const stars = document.querySelectorAll('#star-rating-container i');
  stars.forEach(s => s.classList.add('active'));
  document.getElementById('star-rating-label').textContent = '5 Stars - Excellent & Inspiring!';

  openModal('modal-feedback');
}

async function viewEventFeedback(eventId) {
  try {
    const res = await fetch(`/api/events/${eventId}/feedback`);
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    const data = json.data;
    const ev = (state.events || []).find(e => e.id === Number(eventId)) || {};

    document.getElementById('modal-reviews-event-title').textContent = ev.title || `Workshop #${eventId}`;
    document.getElementById('modal-reviews-event-meta').innerHTML = `
      <span class="stars-gold"><i class="fa-solid fa-star"></i> <strong>${data.average_rating} / 5.0</strong></span>
      <span class="text-muted" style="margin-left: 8px;">(${data.total_reviews} total student reviews)</span>
    `;

    const list = document.getElementById('modal-reviews-list');
    if (!data.reviews || data.reviews.length === 0) {
      list.innerHTML = `<div style="text-align: center; padding: 40px; color: var(--text-muted);">No reviews submitted for this workshop yet.</div>`;
    } else {
      list.innerHTML = data.reviews.map(rev => `
        <div class="review-card">
          <div class="review-card-header">
            <span class="review-author">
              <i class="fa-solid fa-user-graduate text-primary"></i> ${escapeHtml(rev.attendee_name || 'Verified Attendee')}
              <span class="verified-tag"><i class="fa-solid fa-check"></i> Verified Attendee</span>
            </span>
            <span class="stars-gold">${'★'.repeat(rev.rating)}${'☆'.repeat(5 - rev.rating)}</span>
          </div>
          <p class="review-comment-text">${escapeHtml(rev.comment || 'Attended workshop.')}</p>
          <div class="review-date" style="margin-top: 6px;">${formatDateTime(rev.created_at)}</div>
        </div>
      `).join('');
    }

    openModal('modal-reviews');
  } catch (err) {
    showToast('Failed to load reviews.', 'error');
  }
}

async function loadAdminFeedback() {
  try {
    const res = await fetch('/api/admin/feedback-summary');
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    const summary = json.data;
    document.getElementById('kpi-global-rating').textContent = `${summary.global_avg_rating} ★`;
    document.getElementById('kpi-total-reviews').textContent = summary.total_reviews;

    const topEvent = (summary.top_rated_events && summary.top_rated_events.length > 0) ? summary.top_rated_events[0] : null;
    if (topEvent) {
      document.getElementById('kpi-top-rated-title').textContent = topEvent.title.length > 20 ? topEvent.title.substring(0, 18) + '...' : topEvent.title;
      document.getElementById('kpi-top-rated-stars').textContent = `${topEvent.avg_rating} ★ (${topEvent.review_count} reviews)`;
    }

    // Top rated table
    const tbody = document.getElementById('top-rated-events-tbody');
    if (tbody) {
      if (!summary.top_rated_events || summary.top_rated_events.length === 0) {
        tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; padding: 20px;">No reviews recorded yet.</td></tr>`;
      } else {
        tbody.innerHTML = summary.top_rated_events.map(ev => `
          <tr>
            <td><strong>${escapeHtml(ev.title)}</strong></td>
            <td><span class="badge-category">${escapeHtml(ev.category)}</span></td>
            <td>${ev.review_count}</td>
            <td><span class="stars-gold"><i class="fa-solid fa-star"></i> <strong>${ev.avg_rating}</strong></span></td>
          </tr>
        `).join('');
      }
    }

    // Recent reviews feed
    const feed = document.getElementById('feedback-reviews-feed');
    if (feed) {
      if (!summary.recent_reviews || summary.recent_reviews.length === 0) {
        feed.innerHTML = `<div style="text-align: center; padding: 30px; color: var(--text-muted);">No student reviews yet.</div>`;
      } else {
        feed.innerHTML = summary.recent_reviews.map(rev => `
          <div class="review-card">
            <div class="review-card-header">
              <span class="review-author">
                ${escapeHtml(rev.attendee_name)} <span class="verified-tag">Verified</span>
              </span>
              <span class="stars-gold">${'★'.repeat(rev.rating)}${'☆'.repeat(5 - rev.rating)}</span>
            </div>
            <div class="review-event-ref"><i class="fa-solid fa-calendar-check"></i> ${escapeHtml(rev.event_title)}</div>
            <p class="review-comment-text">${escapeHtml(rev.comment || 'No written comment.')}</p>
            <div class="review-date" style="margin-top: 6px;">${formatDateTime(rev.created_at)}</div>
          </div>
        `).join('');
      }
    }
  } catch (err) {
    console.error('Error loading admin feedback:', err);
  }
}

// -------------------------------------------------------------
// Phase 4: Event Recommendations Frontend Controller
// -------------------------------------------------------------

const AVAILABLE_INTEREST_TAGS = [
  'AI & Data Science',
  'Web Development',
  'Cloud & DevOps',
  'Cybersecurity',
  'Design & UI/UX',
  'Mobile Apps',
  'Blockchain',
  'Machine Learning',
  'Software Architecture'
];

function initRecommendations() {
  initInterestPicker();
  document.getElementById('btn-save-interests')?.addEventListener('click', saveUserInterests);
}

function initInterestPicker() {
  const container = document.getElementById('interest-tags-picker');
  if (!container) return;

  const userInterests = (state.currentUser && state.currentUser.interests)
    ? state.currentUser.interests.split(',').map(s => s.trim().toLowerCase())
    : ['ai & data science', 'web development'];

  container.innerHTML = AVAILABLE_INTEREST_TAGS.map(tag => {
    const isActive = userInterests.includes(tag.toLowerCase());
    return `
      <div class="interest-chip ${isActive ? 'active' : ''}" data-tag="${escapeHtml(tag)}">
        ${escapeHtml(tag)}
      </div>
    `;
  }).join('');

  container.querySelectorAll('.interest-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      chip.classList.toggle('active');
    });
  });
}

async function saveUserInterests() {
  const container = document.getElementById('interest-tags-picker');
  if (!container) return;

  const activeChips = container.querySelectorAll('.interest-chip.active');
  const selected = Array.from(activeChips).map(c => c.getAttribute('data-tag'));
  const interestsStr = selected.join(', ');

  try {
    if (state.currentUser) {
      const res = await fetch('/api/auth/profile', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ interests: interestsStr })
      });
      const json = await res.json();
      if (!json.success) throw new Error(json.error);
      state.currentUser.interests = interestsStr;
    }
    showToast('Learning preferences saved! Refreshing recommendations...', 'success');
    await loadRecommendations();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function loadRecommendations() {
  const grid = document.getElementById('recommendations-grid-container');
  const badge = document.getElementById('recom-results-count');
  if (!grid) return;

  try {
    const res = await fetch('/api/recommendations?limit=6');
    const json = await res.json();
    if (!json.success) throw new Error(json.error);

    const recs = json.data || [];
    if (badge) badge.textContent = `${recs.length} Personalized Matches`;

    if (recs.length === 0) {
      grid.innerHTML = `
        <div style="grid-column: 1/-1; text-align: center; padding: 60px 20px; color: var(--text-muted);">
          <i class="fa-solid fa-graduation-cap" style="font-size: 3rem; margin-bottom: 12px; opacity: 0.5;"></i>
          <h3>No New Workshop Matches</h3>
          <p>You are already enrolled in all relevant workshops, or no new events match your criteria.</p>
        </div>
      `;
      return;
    }

    grid.innerHTML = recs.map(ev => {
      const isFull = ev.is_full;
      const fillPercent = Math.min(100, Math.round((ev.registered_count || 0) / (ev.capacity || 1) * 100));
      const bannerImg = ev.image_url || 'https://images.unsplash.com/photo-1540575467063-178a50c2df87?w=800&auto=format&fit=crop&q=80';

      return `
        <div class="event-card">
          <div class="event-card-banner" style="background-image: url('${escapeHtml(bannerImg)}')">
            <div class="event-card-overlay">
              <div class="event-badge-row">
                <span class="badge-category">${escapeHtml(ev.category)}</span>
                <span class="badge-price">${Number(ev.price) === 0 ? 'FREE' : '$' + Number(ev.price).toFixed(2)}</span>
              </div>
            </div>
          </div>

          <div class="event-card-body">
            <div class="badge-recom-reason">
              <i class="fa-solid fa-sparkles"></i> ${escapeHtml(ev.recommendation_reason)}
            </div>

            <h3 class="event-card-title">${escapeHtml(ev.title)}</h3>
            <p class="event-card-desc">${escapeHtml(ev.description || 'Recommended academic workshop.')}</p>

            <div class="event-rating-row" style="display: flex; align-items: center; gap: 6px; margin: 4px 0 10px 0; font-size: 0.85rem;">
              ${(ev.avg_rating && ev.avg_rating > 0) ? `
                <span class="stars-gold"><i class="fa-solid fa-star"></i> <strong>${ev.avg_rating}</strong></span>
                <span class="text-muted" style="cursor: pointer;" onclick="viewEventFeedback(${ev.id})">(${ev.feedback_count} reviews)</span>
              ` : `
                <span class="text-muted" style="font-size: 0.78rem;"><i class="fa-regular fa-star"></i> Featured Session</span>
              `}
            </div>

            <div class="event-details-list">
              <div class="detail-item"><i class="fa-regular fa-calendar"></i> <span>${escapeHtml(ev.date)} &bull; ${escapeHtml(ev.time)}</span></div>
              <div class="detail-item"><i class="fa-solid fa-location-dot"></i> <span>${escapeHtml(ev.location)}</span></div>
              <div class="detail-item"><i class="fa-solid fa-chalkboard-user"></i> <span>Instructor: <strong>${escapeHtml(ev.speaker)}</strong></span></div>
            </div>

            <div class="event-capacity-gauge">
              <div class="gauge-header">
                <span>Enrollment: ${ev.registered_count || 0} / ${ev.capacity}</span>
                <span>${ev.seats_remaining} seats remaining</span>
              </div>
              <div class="progress-track">
                <div class="progress-bar ${isFull ? 'red' : 'green'}" style="width: ${fillPercent}%"></div>
              </div>
            </div>
          </div>

          <div class="event-card-footer">
            ${isFull ? `
              <button class="btn btn-warning btn-sm" onclick="openWaitlistModal(${ev.id}, '${escapeHtml(ev.title)}')">
                <i class="fa-solid fa-clock-rotate-left"></i> Join Waitlist
              </button>
            ` : `
              <button class="btn btn-primary btn-sm" onclick="openQuickRegisterModal(${ev.id})">
                <i class="fa-solid fa-user-plus"></i> Register
              </button>
            `}
            <button class="btn btn-secondary btn-sm" onclick="openEventDetailsModal(${ev.id})" title="Details">
              <i class="fa-solid fa-circle-info"></i> Details
            </button>
          </div>
        </div>
      `;
    }).join('');
  } catch (err) {
    console.error('Error loading recommendations:', err);
  }
}

// -------------------------------------------------------------
// Phase 5: Interactive Event Calendar Frontend Controller
// -------------------------------------------------------------

function initCalendar() {
  state.calendarDate = new Date('2026-11-01');

  document.getElementById('cal-prev-btn')?.addEventListener('click', () => {
    state.calendarDate.setMonth(state.calendarDate.getMonth() - 1);
    renderCalendar();
  });

  document.getElementById('cal-next-btn')?.addEventListener('click', () => {
    state.calendarDate.setMonth(state.calendarDate.getMonth() + 1);
    renderCalendar();
  });

  document.getElementById('cal-today-btn')?.addEventListener('click', () => {
    state.calendarDate = new Date('2026-11-01');
    renderCalendar();
  });

  document.getElementById('cal-category-filter')?.addEventListener('change', () => {
    renderCalendar();
  });
}

function renderCalendar() {
  const container = document.getElementById('calendar-days-container');
  const titleEl = document.getElementById('calendar-month-title');
  if (!container || !titleEl) return;

  const curDate = state.calendarDate || new Date('2026-11-01');
  const year = curDate.getFullYear();
  const month = curDate.getMonth(); // 0-indexed

  const monthNames = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'
  ];
  titleEl.textContent = `${monthNames[month]} ${year}`;

  const categoryFilter = document.getElementById('cal-category-filter')?.value || 'all';

  // Filter events
  let events = state.events || [];
  if (categoryFilter !== 'all') {
    events = events.filter(e => (e.category || '').toLowerCase() === categoryFilter.toLowerCase());
  }

  // Map events by date (YYYY-MM-DD)
  const eventMap = {};
  events.forEach(ev => {
    if (!ev.date) return;
    const dStr = ev.date.trim();
    if (!eventMap[dStr]) eventMap[dStr] = [];
    eventMap[dStr].push(ev);
  });

  // Calculate days layout
  const firstDayIndex = new Date(year, month, 1).getDay(); // 0 for Sun
  const totalDays = new Date(year, month + 1, 0).getDate();
  const prevMonthTotalDays = new Date(year, month, 0).getDate();

  let daysHtml = '';

  // Previous month overflow days
  for (let i = firstDayIndex - 1; i >= 0; i--) {
    const prevDay = prevMonthTotalDays - i;
    daysHtml += `
      <div class="calendar-day-cell other-month">
        <div class="cal-day-header"><span class="cal-day-num">${prevDay}</span></div>
      </div>
    `;
  }

  // Current month days
  for (let day = 1; day <= totalDays; day++) {
    const dayStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
    const dayEvents = eventMap[dayStr] || [];
    const isToday = (day === 15 && month === 10 && year === 2026);

    let eventsHtml = '';
    dayEvents.forEach(ev => {
      let catClass = 'cat-default';
      const cat = (ev.category || '').toLowerCase();
      if (cat.includes('ai') || cat.includes('data')) catClass = 'cat-ai';
      else if (cat.includes('web')) catClass = 'cat-web';
      else if (cat.includes('cloud') || cat.includes('devops')) catClass = 'cat-cloud';
      else if (cat.includes('sec') || cat.includes('hack')) catClass = 'cat-sec';
      else if (cat.includes('design') || cat.includes('ui')) catClass = 'cat-design';

      const timeStr = ev.time ? ev.time.split('-')[0].trim() : '';
      const seatBadge = ev.is_full ? '🔴' : '🟢';

      eventsHtml += `
        <div class="cal-event-pill ${catClass}" onclick="openEventDetailsModal(${ev.id})" title="${escapeHtml(ev.title)} (${ev.seats_remaining} seats remaining)">
          <span>${seatBadge} ${escapeHtml(timeStr)}</span> <strong>${escapeHtml(ev.title)}</strong>
        </div>
      `;
    });

    daysHtml += `
      <div class="calendar-day-cell ${isToday ? 'today' : ''}">
        <div class="cal-day-header">
          <span class="cal-day-num">${day}</span>
          ${dayEvents.length > 0 ? `<span class="badge" style="background: rgba(79, 70, 229, 0.3); font-size: 0.68rem; padding: 2px 5px;">${dayEvents.length}</span>` : ''}
        </div>
        <div class="cal-events-list">
          ${eventsHtml}
        </div>
      </div>
    `;
  }

  // Next month overflow days to ensure complete rows (35 or 42 cells)
  const currentCellCount = firstDayIndex + totalDays;
  const targetCells = currentCellCount > 35 ? 42 : 35;
  const nextMonthDays = targetCells - currentCellCount;
  for (let d = 1; d <= nextMonthDays; d++) {
    daysHtml += `
      <div class="calendar-day-cell other-month">
        <div class="cal-day-header"><span class="cal-day-num">${d}</span></div>
      </div>
    `;
  }

  container.innerHTML = daysHtml;
}

function openEventDetailsModal(eventId) {
  const ev = (state.events || []).find(e => e.id === Number(eventId));
  if (!ev) return;

  document.getElementById('modal-details-title').textContent = ev.title;
  document.getElementById('modal-details-category').textContent = ev.category;
  document.getElementById('modal-details-desc').textContent = ev.description || 'No description provided.';
  document.getElementById('modal-details-datetime').textContent = `${ev.date} • ${ev.time}`;
  document.getElementById('modal-details-location').textContent = ev.location;
  document.getElementById('modal-details-speaker').textContent = ev.speaker;
  document.getElementById('modal-details-capacity').textContent = `${ev.registered_count || 0} / ${ev.capacity} Seats (${ev.seats_remaining} available)`;
  document.getElementById('modal-details-price').textContent = Number(ev.price) === 0 ? 'FREE' : `$${Number(ev.price).toFixed(2)}`;

  const ratingBox = document.getElementById('modal-details-rating-box');
  if (ratingBox) {
    if (ev.avg_rating && ev.avg_rating > 0) {
      ratingBox.innerHTML = `
        <div style="background: rgba(245, 158, 11, 0.1); border: 1px solid rgba(245, 158, 11, 0.25); padding: 8px 12px; border-radius: var(--radius-sm); display: flex; align-items: center; justify-content: space-between;">
          <span class="stars-gold"><i class="fa-solid fa-star"></i> <strong>${ev.avg_rating} / 5.0</strong> (${ev.feedback_count} reviews)</span>
          <button type="button" class="btn btn-outline btn-sm" onclick="closeModal('modal-event-details'); viewEventFeedback(${ev.id});">View Reviews</button>
        </div>
      `;
    } else {
      ratingBox.innerHTML = `<span class="text-muted" style="font-size: 0.85rem;"><i class="fa-regular fa-star"></i> No student reviews yet.</span>`;
    }
  }

  const actionBtn = document.getElementById('modal-details-action-btn');
  if (actionBtn) {
    if (ev.is_full) {
      actionBtn.className = 'btn btn-warning';
      actionBtn.innerHTML = '<i class="fa-solid fa-clock-rotate-left"></i> Join Waitlist';
      actionBtn.onclick = () => {
        closeModal('modal-event-details');
        openWaitlistModal(ev.id, ev.title);
      };
    } else {
      actionBtn.className = 'btn btn-primary';
      actionBtn.innerHTML = '<i class="fa-solid fa-user-plus"></i> Register for Workshop';
      actionBtn.onclick = () => {
        closeModal('modal-event-details');
        openQuickRegisterModal(ev.id);
      };
    }
  }

  openModal('modal-event-details');
}

// -------------------------------------------------------------
// In-App Notification Center Controller
// -------------------------------------------------------------

async function checkUnreadNotifications() {
  if (!state.currentUser) return;
  try {
    const res = await fetch('/api/notifications');
    const json = await res.json();
    if (json.success && json.count > 0) {
      const dot = document.getElementById('badge-notifications-count');
      if (dot) dot.style.display = 'block';
    }
  } catch (err) {
    // silently ignore background check error
  }
}

async function openNotificationsModal() {
  const list = document.getElementById('notifications-feed-list');
  const dot = document.getElementById('badge-notifications-count');
  if (dot) dot.style.display = 'none';

  if (!list) return;
  list.innerHTML = `<div style="text-align: center; padding: 30px; color: var(--text-muted);"><i class="fa-solid fa-spinner fa-spin"></i> Loading notifications...</div>`;
  openModal('modal-notifications');

  try {
    const res = await fetch('/api/notifications');
    const json = await res.json();
    if (!json.success || !json.data || json.data.length === 0) {
      list.innerHTML = `
        <div style="text-align: center; padding: 40px; color: var(--text-muted);">
          <i class="fa-regular fa-bell-slash" style="font-size: 2.2rem; margin-bottom: 10px; opacity: 0.5;"></i>
          <p>No notifications or transaction alerts yet.</p>
        </div>
      `;
      return;
    }

    list.innerHTML = json.data.map(n => {
      let iconClass = 'notif-icon-reg';
      let icon = 'fa-envelope';
      if (n.type === 'certificate') { iconClass = 'notif-icon-cert'; icon = 'fa-award'; }
      else if (n.type === 'waitlist' || n.type === 'waitlist_promoted') { iconClass = 'notif-icon-wl'; icon = 'fa-clock-rotate-left'; }
      else if (n.type === 'reminder') { iconClass = 'notif-icon-remind'; icon = 'fa-bell'; }
      else if (n.type === 'cancellation') { iconClass = 'notif-icon-cancel'; icon = 'fa-ban'; }
      else if (n.type === 'event_update') { iconClass = 'notif-icon-wl'; icon = 'fa-triangle-exclamation'; }

      return `
        <div class="notif-card">
          <div class="notif-icon-circle ${iconClass}"><i class="fa-solid ${icon}"></i></div>
          <div class="notif-body">
            <div class="notif-subject">${escapeHtml(n.subject)}</div>
            <div class="notif-message">${escapeHtml(n.message)}</div>
            <div class="notif-time"><i class="fa-regular fa-clock"></i> ${formatDateTime(n.created_at)}</div>
          </div>
        </div>
      `;
    }).join('');
  } catch (err) {
    list.innerHTML = `<div style="text-align: center; padding: 20px; color: var(--danger);">Failed to load notifications.</div>`;
  }
}
