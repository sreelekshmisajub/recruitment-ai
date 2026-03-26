const user = JSON.parse(localStorage.getItem('user'));

function showSection(id) {
    if (!user && id !== 'auth') return;
    document.getElementById('dashboard-section').style.display = id === 'dashboard' ? 'block' : 'none';
    document.getElementById('jobs-section').style.display = id === 'jobs' ? 'block' : 'none';
    document.getElementById('auth-section').style.display = id === 'auth' ? 'block' : 'none';
}

document.addEventListener('DOMContentLoaded', () => {
    checkAuth();
    setupAuthGallery();
    loadDashboard();
    loadJobs();
});

let isRegister = false;

function setupAuthGallery() {
    const toggleBtn = document.getElementById('auth-toggle');
    const authTitle = document.getElementById('auth-title');
    const regSection = document.getElementById('register-only');
    const authForm = document.getElementById('auth-form');

    toggleBtn.addEventListener('click', (e) => {
        e.preventDefault();
        isRegister = !isRegister;
        authTitle.innerText = isRegister ? 'Candidate Sign Up' : 'Candidate Login';
        regSection.style.display = isRegister ? 'block' : 'none';
        document.getElementById('auth-toggle-text').innerText = isRegister ? 'Already have an account?' : "Don't have an account?";
        toggleBtn.innerText = isRegister ? 'Login' : 'Sign Up';
    });

    authForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const username = document.getElementById('username').value;
        const password = document.getElementById('password').value;

        try {
            let user;
            if (isRegister) {
                const email = document.getElementById('email').value;
                const phone = document.getElementById('phone').value;
                user = await registerUser({ username, password, email, phone });
                alert('Registration successful! Please login.');
                toggleBtn.click();
            } else {
                user = await loginUser(username, password);
                localStorage.setItem('user', JSON.stringify(user));
                window.location.reload();
            }
        } catch (err) {
            alert(err.message);
        }
    });
}

function checkAuth() {
    if (!user) {
        showSection('auth');
        document.getElementById('nav-links').style.display = 'none';
    } else {
        showSection('dashboard');
    }
}

async function loadJobs() {
    try {
        const jobs = await apiRequest('/jobs/posts/');
        const container = document.getElementById('jobs-list');
        container.innerHTML = jobs.map(job => `
            <div class="clay-card job-card">
                <span class="badge badge-purple" style="width: fit-content; margin-bottom: 0.5rem;">New</span>
                <h3>${job.title}</h3>
                <p style="color: var(--text-muted); font-size: 0.9rem; margin: 1rem 0;">${job.description.substring(0, 100)}...</p>
                <div style="margin-top: auto;">
                    <p style="font-size: 0.8rem; margin-bottom: 1rem;">Experience: ${job.min_experience}+ years</p>
                    <button class="btn-primary" style="width: 100%;" onclick="openApplyModal('${job.id}', '${job.title}')">Apply Now</button>
                </div>
            </div>
        `).join('');
    } catch (err) {
        console.error('Failed to load jobs', err);
    }
}

async function loadDashboard() {
    const user = JSON.parse(localStorage.getItem('user'));
    if (!user) return;

    try {
        const apps = await apiRequest('/jobs/applications/');
        const container = document.getElementById('applications-list');

        if (apps.length === 0) {
            container.innerHTML = '<p style="grid-column: 1/-1; text-align: center; color: var(--text-muted);">No applications found yet. Start applying!</p>';
            return;
        }

        container.innerHTML = apps.map(app => `
            <div class="clay-card job-card">
                <div style="display: flex; justify-content: space-between; align-items: start;">
                    <div>
                        <span class="badge ${getStatusClass(app.status)}">${app.status}</span>
                        <h3 style="margin-top: 0.5rem;">${app.job_title}</h3>
                    </div>
                    <div class="suitability-gauge">
                        ${app.suitability_score || 'AI'}
                    </div>
                </div>
                <p style="font-size: 0.8rem; color: var(--text-muted);">Applied on: ${new Date(app.applied_at).toLocaleDateString()}</p>
                <div style="margin-top: 1rem; padding-top: 1rem; border-top: 1px solid var(--glass-border);">
                    <p style="font-size: 0.8rem;">Suitability: ${app.suitability_score ? 'High Probability' : 'Calculating...'}</p>
                </div>
            </div>
        `).join('');
    } catch (err) {
        console.error('Failed to load dashboard', err);
    }
}

function getStatusClass(status) {
    switch (status) {
        case 'Accepted': return 'badge-green';
        case 'Rejected': return 'badge-red';
        default: return 'badge-blue';
    }
}

function openApplyModal(id, title) {
    document.getElementById('modal-job-id').value = id;
    document.getElementById('modal-job-title').innerText = title;
    document.getElementById('apply-modal').style.display = 'flex';
}

function closeModal() {
    document.getElementById('apply-modal').style.display = 'none';
}

document.getElementById('apply-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const jobId = document.getElementById('modal-job-id').value;
    const file = document.getElementById('resume-file').files[0];

    const formData = new FormData();
    formData.append('job', jobId);
    formData.append('resume', file);

    try {
        await apiRequest('/jobs/applications/', {
            method: 'POST',
            body: formData
            // Note: apiRequest needs to handle FormData correctly (no JSON headers)
        });
        alert('Application submitted! AI is analyzing your resume...');
        closeModal();
        loadDashboard();
    } catch (err) {
        alert(err.message);
    }
});
