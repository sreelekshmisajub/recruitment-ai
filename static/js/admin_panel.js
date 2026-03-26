document.addEventListener('DOMContentLoaded', () => {
    loadAdminStats();
    loadAdminUsers();
    loadAdminJobs();
});

function showAdminSection(id) {
    document.getElementById('admin-analytics-section').style.display = id === 'analytics' ? 'block' : 'none';
    document.getElementById('admin-users-section').style.display = id === 'users' ? 'block' : 'none';
    document.getElementById('admin-jobs-section').style.display = id === 'jobs' ? 'block' : 'none';

    // Update sidebar active state
    document.querySelectorAll('.sidebar-link').forEach(link => {
        link.classList.toggle('active', link.innerText.toLowerCase().includes(id.substring(0, 3)));
    });
}

async function loadAdminStats() {
    try {
        const users = await apiRequest('/users/');
        const jobs = await apiRequest('/jobs/posts/');
        const apps = await apiRequest('/jobs/applications/');

        const candidates = users.filter(u => u.role === 'candidate');
        const recruiters = users.filter(u => u.role === 'recruiter');

        document.getElementById('admin-total-candidates').textContent = candidates.length;
        document.getElementById('admin-total-recruiters').textContent = recruiters.length;
        document.getElementById('admin-total-jobs').textContent = jobs.length;
        document.getElementById('admin-total-apps').textContent = apps.length;
    } catch (err) {
        console.error('Master Stats Load Error', err);
    }
}

async function loadAdminUsers() {
    try {
        const users = await apiRequest('/users/');
        const tbody = document.getElementById('admin-users-tbody');

        tbody.innerHTML = users.map(user => `
            <tr>
                <td>${user.username}</td>
                <td>${user.email || 'N/A'}</td>
                <td><span class="badge ${user.role === 'recruiter' ? 'badge-purple' : 'badge-blue'}">${user.role}</span></td>
                <td>
                    <button class="btn-primary" style="padding: 0.2rem 0.5rem; font-size: 0.7rem; background: #334155;" onclick="alert('User editing locked in Master Console')">Edit</button>
                </td>
            </tr>
        `).join('');
    } catch (err) {
        console.error('User Fetch Error', err);
    }
}

async function loadAdminJobs() {
    try {
        const jobs = await apiRequest('/jobs/posts/');
        const tbody = document.getElementById('admin-jobs-tbody');

        tbody.innerHTML = jobs.map(job => `
            <tr>
                <td>${job.title}</td>
                <td>${job.recruiter_name}</td>
                <td>0</td> <!-- Placeholder for app count per job -->
                <td><span class="badge badge-green">Active</span></td>
                <td>
                    <button class="btn-primary" style="padding: 0.2rem 0.5rem; font-size: 0.7rem; background: #dc2626;" onclick="deleteJob(${job.id})">Delete</button>
                </td>
            </tr>
        `).join('');
    } catch (err) {
        console.error('Job Audit Error', err);
    }
}

async function deleteJob(id) {
    if (!confirm('Are you sure you want to delete this job posting?')) return;
    try {
        await apiRequest(`/jobs/posts/${id}/`, { method: 'DELETE' });
        loadAdminJobs();
        loadAdminStats();
    } catch (err) {
        alert(err.message);
    }
}
