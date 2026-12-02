// api.js

export const SCORE_EXTENSIONS = ['.pdf', '.xml', '.musicxml', '.mxl', '.mscz', '.sib'];
export const AUDIO_EXTENSIONS = ['.mp3', '.wav', '.m4a', '.ogg', '.flac', '.aac', '.aiff', '.wma'];
export const ALL_SUPPORTED_EXTENSIONS = [...SCORE_EXTENSIONS, ...AUDIO_EXTENSIONS];

export function isAudioFile(extOrFilename) {
    if (!extOrFilename) return false;
    const ext = extOrFilename.includes('.') ? '.' + extOrFilename.split('.').pop().toLowerCase() : extOrFilename.toLowerCase();
    return AUDIO_EXTENSIONS.includes(ext);
}

export function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100%)';
        toast.style.transition = 'all 0.3s ease';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

async function fetchWithToast(url, options = {}) {
    try {
        const response = await fetch(url, options);
        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            const msg = errData.detail || 'An error occurred';
            throw new Error(msg);
        }
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function fetchScores(query = '') {
    const url = `/api/scores${query ? `?q=${encodeURIComponent(query)}` : ''}`;
    return fetchWithToast(url);
}

export async function fetchScore(id) {
    return fetchWithToast(`/api/scores/${id}`);
}

export async function savePracticeSession(id, session) {
    return fetchWithToast(`/api/scores/${encodeURIComponent(id)}/practice`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(session)
    });
}

export async function createScore(formData) {
    try {
        const response = await fetch('/api/scores', {
            method: 'POST',
            body: formData
        });
        if (!response.ok) throw new Error('Failed to create score');
        showToast('Score created successfully', 'success');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function updateScore(id, data) {
    try {
        const response = await fetch(`/api/scores/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        if (!response.ok) throw new Error('Failed to update score');
        showToast('Score updated', 'success');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function deleteScore(id) {
    try {
        const response = await fetch(`/api/scores/${id}`, { method: 'DELETE' });
        if (!response.ok) throw new Error('Failed to delete score');
        showToast('Score deleted', 'info');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function rescanScores() {
    try {
        const response = await fetch('/api/rescan', { method: 'POST' });
        if (!response.ok) throw new Error('Rescan failed');
        showToast('Library rescanned', 'success');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function fetchSuggestions() {
    return fetchWithToast('/api/suggestions');
}

export async function openInNativeApp(path) {
    try {
        const response = await fetch('/api/open', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path })
        });
        if (!response.ok) {
            const errData = await response.json().catch(() => ({}));
            throw new Error(errData.detail || 'Failed to open file');
        }
        const data = await response.json().catch(() => ({}));
        showToast(data.message || 'Opened in application', 'success');
        return true;
    } catch (error) {
        showToast(error.message, 'error');
        return false;
    }
}

export function getFileUrl(path) {
    const encodedPath = String(path)
        .split('/')
        .map(segment => encodeURIComponent(segment))
        .join('/');
    return `/api/files/${encodedPath}`;
}

export function getThumbnailUrl(id) {
    return `/api/thumbnails/${id}`;
}

export async function uploadFiles(scoreId, formData) {
    try {
        const response = await fetch(`/api/scores/${scoreId}/files`, {
            method: 'POST',
            body: formData
        });
        if (!response.ok) throw new Error('Failed to upload files');
        showToast('Files uploaded', 'success');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function compressScoreFile(scoreId, filename) {
    try {
        const response = await fetch(`/api/scores/${scoreId}/files/${encodeURIComponent(filename)}/compress`, {
            method: 'POST'
        });
        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            throw new Error(err.detail || 'Compression failed');
        }
        const data = await response.json();
        const res = data.result || {};
        if (res.compressed) {
            showToast(`Optimized! Saved ${(res.saved_bytes / (1024 * 1024)).toFixed(1)} MB (${res.savings_percent}% reduction)`, 'success');
        } else {
            showToast(res.message || 'PDF is already optimal', 'info');
        }
        return data;
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function fetchPlaylists() {
    return fetchWithToast('/api/playlists');
}

export async function createPlaylist(name) {
    try {
        const response = await fetch('/api/playlists', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name })
        });
        if (!response.ok) throw new Error('Failed to create playlist');
        showToast(`Playlist "${name}" created`, 'success');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}


export async function renamePlaylist(oldName, newName) {
    try {
        const response = await fetch(`/api/playlists/${encodeURIComponent(oldName)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ new_name: newName })
        });
        if (!response.ok) throw new Error('Failed to rename playlist');
        showToast(`Playlist renamed to "${newName}"`, 'success');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function deletePlaylist(name) {
    try {
        const response = await fetch(`/api/playlists/${encodeURIComponent(name)}`, { method: 'DELETE' });
        if (!response.ok) throw new Error('Failed to delete playlist');
        showToast(`Playlist "${name}" removed`, 'info');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

// --- Email API ---

export async function fetchEmailSettings() {
    return fetchWithToast('/api/email/settings');
}

export async function saveEmailSettings(settings) {
    try {
        const response = await fetch('/api/email/settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(settings)
        });
        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            throw new Error(err.detail || 'Failed to save email settings');
        }
        showToast('Email settings saved', 'success');
        return await response.json();
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function testEmailSettings(overrides = null) {
    try {
        const response = await fetch('/api/email/test', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: overrides ? JSON.stringify(overrides) : JSON.stringify({})
        });
        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            throw new Error(err.detail || 'Connection test failed');
        }
        const data = await response.json();
        showToast(data.message || 'SMTP connection successful', 'success');
        return data;
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}

export async function sendEmailPdf({ to, subject, message, filePath, sendAsLink = false, compress = true }) {
    try {
        const response = await fetch('/api/email/send', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                to,
                subject,
                message,
                file_path: filePath,
                send_as_link: sendAsLink,
                compress: compress
            })
        });
        if (!response.ok) {
            const err = await response.json().catch(() => ({}));
            throw new Error(err.detail || 'Failed to send email');
        }
        const data = await response.json();
        showToast(data.message || 'Email sent successfully!', 'success');
        return data;
    } catch (error) {
        showToast(error.message, 'error');
        throw error;
    }
}
