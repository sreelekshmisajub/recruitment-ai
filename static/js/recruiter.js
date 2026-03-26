document.addEventListener('DOMContentLoaded', () => {
    loadJobs();
    loadApplications();
    setupForm();
});

let allApps = [];

function showSection(id) {
    document.getElementById('overview-section').style.display = id === 'overview' ? 'block' : 'none';
    document.getElementById('post-job-section').style.display = id === 'post-job' ? 'block' : 'none';
}

async function loadJobs() {
    try {
        const jobs = await apiRequest('/jobs/posts/');
        const select = document.getElementById('filter-job');

        // Populate filter
        jobs.forEach(job => {
            const opt = document.createElement('option');
            opt.value = job.id;
            opt.textContent = job.title;
            select.appendChild(opt);
        });

        document.getElementById('stats-active-jobs').textContent = jobs.length;
    } catch (err) {
        console.error('Failed to load jobs', err);
    }
}

async function loadApplications() {
    const tableBody = document.getElementById('apps-tbody');
    const loader = document.getElementById('table-loader');

    loader.style.display = 'block';
    tableBody.innerHTML = '';

    try {
        allApps = await apiRequest('/jobs/applications/');
        const jobId = document.getElementById('filter-job').value;
        const minScore = parseInt(document.getElementById('filter-score').value);

        let filtered = allApps;
        if (jobId) filtered = filtered.filter(a => a.job == jobId);
        if (minScore > 0) filtered = filtered.filter(a => (a.suitability_score || 0) >= minScore);

        // Stats
        document.getElementById('stats-total-apps').textContent = filtered.length;
        const avg = filtered.length ? (filtered.reduce((acc, current) => acc + (current.suitability_score || 0), 0) / filtered.length).toFixed(0) : 0;
        document.getElementById('stats-avg-score').textContent = `${avg}%`;

        tableBody.innerHTML = filtered.map(app => `
            <tr>
                <td>
                    <div style="font-weight: 600;">${app.candidate_name}</div>
                    <div style="font-size: 0.7rem; color: var(--text-muted);">Verified Candidate</div>
                </td>
                <td>${app.job_title}</td>
                <td style="font-weight: 800; color: ${app.suitability_score > 70 ? '#4ade80' : app.suitability_score > 40 ? '#fbbf24' : '#f87171'}">
                    ${app.suitability_score ? app.suitability_score + '%' : 'Processing...'}
                </td>
                <td><span class="badge ${getStatusClass(app.status)}">${app.status}</span></td>
                <td>${new Date(app.applied_at).toLocaleDateString()}</td>
                <td>
                    <button class="btn-primary" style="padding: 0.4rem 1rem; font-size: 0.8rem;" onclick="viewCandidate(${app.id})">View Analytics</button>
                </td>
            </tr>
        `).join('');
    } catch (err) {
        console.error('Failed to load apps', err);
    } finally {
        loader.style.display = 'none';
    }
}

function getStatusClass(status) {
    if (status === 'Accepted') return 'badge-green';
    if (status === 'Rejected') return 'badge-red';
    return 'badge-blue';
}

function setupForm() {
    document.getElementById('job-form').addEventListener('submit', async (e) => {
        e.preventDefault();
        const data = {
            title: document.getElementById('job-title').value,
            description: document.getElementById('job-description').value,
            required_skills: document.getElementById('job-skills').value.split(',').map(s => s.trim()),
            min_experience: parseInt(document.getElementById('job-exp').value),
            required_education: document.getElementById('job-edu').value.split(',').map(s => s.trim())
        };

        try {
            await apiRequest('/jobs/posts/', {
                method: 'POST',
                body: data
            });
            alert('Job posted successfully and listed in the portal.');
            showSection('overview');
            loadJobs();
        } catch (err) {
            alert(err.message);
        }
    });
}

async function viewCandidate(id) {
    const app = allApps.find(a => a.id === id);
    if (!app) return;

    document.getElementById('modal-candidate-name').textContent = app.candidate_name;
    document.getElementById('modal-candidate-job').textContent = app.job_title;
    document.getElementById('modal-score').textContent = `${app.suitability_score || 0}%`;

    // In a real app, parsed_data might be a JSON object, here we display nicely
    let analysisText = "No detailed analysis found.";
    if (app.parsed_data) {
        analysisText = `
            <p><strong>Top Skills:</strong> ${app.parsed_data.skills?.join(', ') || 'None'}</p>
            <p><strong>Education:</strong> ${app.parsed_data.education?.join(' | ') || 'N/A'}</p>
            <p><strong>Experience:</strong> ${app.parsed_data.experience_years} years detected</p>
        `;
    }
    document.getElementById('modal-analysis').innerHTML = analysisText;

    // Actions
    document.getElementById('btn-accept').onclick = () => updateStatus(id, 'Accepted');
    document.getElementById('btn-reject').onclick = () => updateStatus(id, 'Rejected');

    document.getElementById('candidate-modal').style.display = 'flex';
}

function closeModal() {
    document.getElementById('candidate-modal').style.display = 'none';
}

async function updateStatus(id, status) {
    try {
        await apiRequest(`/jobs/applications/${id}/`, {
            method: 'PATCH',
            body: { status }
        });
        alert(`Candidate status updated to: ${status}`);
        closeModal();
        loadApplications();
    } catch (err) {
        alert(err.message);
    }
}
