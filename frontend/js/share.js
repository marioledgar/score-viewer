// share.js - PDF Email and Native Sharing module
import * as api from './api.js';

let activeScore = null;
let activeFilePath = '';
let activeFilename = '';
let availablePdfs = [];
let smtpSettings = null;
let currentTab = 'send';

const PRESETS = {
    gmail: {
        host: 'smtp.gmail.com',
        port: 587,
        security: 'tls',
        help: 'For Gmail, use an App Password generated at Google Account > Security > 2-Step Verification > App passwords.'
    },
    outlook: {
        host: 'smtp.office365.com',
        port: 587,
        security: 'tls',
        help: 'For Outlook/Office 365, use your Microsoft email address and password (or App Password if 2FA is active).'
    },
    icloud: {
        host: 'smtp.mail.me.com',
        port: 587,
        security: 'tls',
        help: 'For iCloud Mail, generate an app-specific password at appleid.apple.com.'
    },
    yahoo: {
        host: 'smtp.mail.yahoo.com',
        port: 587,
        security: 'tls',
        help: 'For Yahoo, generate an App Password in your Yahoo Account Security settings.'
    },
    custom: {
        host: '',
        port: 587,
        security: 'tls',
        help: ''
    }
};

export function initShareModal() {
    const modal = document.getElementById('share-email-modal');
    if (!modal) return;

    // Tabs
    const tabSend = document.getElementById('share-tab-send-btn');
    const tabSettings = document.getElementById('share-tab-settings-btn');
    if (tabSend) tabSend.addEventListener('click', () => switchTab('send'));
    if (tabSettings) tabSettings.addEventListener('click', () => switchTab('settings'));

    // Close buttons
    const closeBtn = document.getElementById('share-modal-close');
    const cancelBtn = document.getElementById('share-cancel-btn');
    if (closeBtn) closeBtn.addEventListener('click', closeShareModal);
    if (cancelBtn) cancelBtn.addEventListener('click', closeShareModal);

    // Click outside modal body to close
    modal.addEventListener('click', (e) => {
        if (e.target === modal) closeShareModal();
    });

    // Send Form
    const sendBtn = document.getElementById('share-send-btn');
    if (sendBtn) {
        sendBtn.addEventListener('click', handleSendEmail);
    }

    // Send as link checkbox toggle
    const linkCheck = document.getElementById('share-send-as-link-check');
    if (linkCheck) {
        linkCheck.addEventListener('change', () => {
            updateSendButtonLabel();
        });
    }

    // Configure SMTP link in warning alert
    const configLink = document.getElementById('share-goto-smtp');
    if (configLink) {
        configLink.addEventListener('click', (e) => {
            e.preventDefault();
            switchTab('settings');
        });
    }

    // Multi-PDF File Switcher in Send Tab
    const fileSelect = document.getElementById('share-file-select');
    if (fileSelect) {
        fileSelect.addEventListener('change', (e) => {
            const selectedPath = e.target.value;
            const found = availablePdfs.find(f => f.path === selectedPath);
            if (found) {
                activeFilePath = found.path;
                activeFilename = found.name;
                updateDefaultSubjectAndMessage();
                updateFileBadge();
            }
        });
    }

    // Device Sharing (Web Share API)
    const deviceBtn = document.getElementById('share-device-btn');
    if (deviceBtn) {
        deviceBtn.addEventListener('click', handleDeviceShare);
    }

    // Mail Client (mailto:)
    const mailtoBtn = document.getElementById('share-mailto-btn');
    if (mailtoBtn) {
        mailtoBtn.addEventListener('click', handleMailto);
    }

    // Download PDF
    const downloadBtn = document.getElementById('share-download-btn');
    if (downloadBtn) {
        downloadBtn.addEventListener('click', handleDownload);
    }

    // Preset selector in Settings
    const presetSelect = document.getElementById('smtp-preset-select');
    if (presetSelect) {
        presetSelect.addEventListener('change', (e) => {
            applyPreset(e.target.value);
        });
    }

    // Toggle password reveal
    const pwToggle = document.getElementById('smtp-pw-toggle');
    const pwInput = document.getElementById('smtp-password-input');
    if (pwToggle && pwInput) {
        pwToggle.addEventListener('click', () => {
            const isPw = pwInput.type === 'password';
            pwInput.type = isPw ? 'text' : 'password';
            pwToggle.setAttribute('title', isPw ? 'Hide password' : 'Show password');
        });
    }

    // Test Connection
    const testBtn = document.getElementById('smtp-test-btn');
    if (testBtn) {
        testBtn.addEventListener('click', handleTestConnection);
    }

    // Save Settings
    const saveBtn = document.getElementById('smtp-save-btn');
    if (saveBtn) {
        saveBtn.addEventListener('click', handleSaveSettings);
    }

    // Back to Send button
    const backBtn = document.getElementById('smtp-back-btn');
    if (backBtn) {
        backBtn.addEventListener('click', () => switchTab('send'));
    }
}

function switchTab(tab) {
    currentTab = tab;
    const tabSend = document.getElementById('share-tab-send-btn');
    const tabSettings = document.getElementById('share-tab-settings-btn');
    const panelSend = document.getElementById('share-panel-send');
    const panelSettings = document.getElementById('share-panel-settings');
    const testResult = document.getElementById('smtp-test-result');

    if (testResult) testResult.hidden = true;

    if (tab === 'send') {
        if (tabSend) tabSend.classList.add('active');
        if (tabSettings) tabSettings.classList.remove('active');
        if (panelSend) panelSend.hidden = false;
        if (panelSettings) panelSettings.hidden = true;
    } else {
        if (tabSend) tabSend.classList.remove('active');
        if (tabSettings) tabSettings.classList.add('active');
        if (panelSend) panelSend.hidden = true;
        if (panelSettings) panelSettings.hidden = false;
        loadSettingsIntoForm();
    }
}

export async function openShareModal({ score, filePath, filename, scoreFiles }) {
    activeScore = score || null;
    activeFilePath = filePath || '';
    activeFilename = filename || '';

    // Extract all PDF files
    const allFiles = scoreFiles || score?.files || [];
    availablePdfs = allFiles.filter(f => (f.ext || '').toLowerCase() === '.pdf' || (f.name || '').toLowerCase().endsWith('.pdf'));

    if (!activeFilePath && availablePdfs.length > 0) {
        activeFilePath = availablePdfs[0].path;
        activeFilename = availablePdfs[0].name;
    }

    // Title & Composer in summary
    const titleEl = document.getElementById('share-score-title');
    const compEl = document.getElementById('share-score-composer');
    const composer = activeScore?.composer || '';
    const title = activeScore?.title || activeFilename || 'Musical Score';

    if (titleEl) titleEl.textContent = title;
    if (compEl) compEl.textContent = composer || 'Unknown Composer';

    // File Selector / Badge
    const selectWrapper = document.getElementById('share-file-select-group');
    const fileSelect = document.getElementById('share-file-select');
    if (fileSelect && selectWrapper) {
        if (availablePdfs.length > 1) {
            selectWrapper.hidden = false;
            fileSelect.innerHTML = availablePdfs.map(f => {
                const label = f.label ? `${f.label} (${f.name})` : f.name;
                return `<option value="${escapeAttr(f.path)}" ${f.path === activeFilePath ? 'selected' : ''}>${escapeHtml(label)}</option>`;
            }).join('');
        } else {
            selectWrapper.hidden = true;
        }
    }

    updateFileBadge();
    updateDefaultSubjectAndMessage();

    // Remember last used email address
    const toInput = document.getElementById('share-to-input');
    if (toInput && !toInput.value) {
        toInput.value = localStorage.getItem('score_viewer_last_share_email') || '';
    }

    // Switch to send tab by default
    switchTab('send');

    // Check device Web Share support
    updateDeviceShareSupport();

    // Show modal
    const modal = document.getElementById('share-email-modal');
    if (modal) modal.hidden = false;

    // Refresh email settings from server
    try {
        smtpSettings = await api.fetchEmailSettings();
        updateSmtpStatus();
    } catch (e) {
        console.error('Error fetching email settings:', e);
    }
}

export function closeShareModal() {
    const modal = document.getElementById('share-email-modal');
    if (modal) modal.hidden = true;
    const testResult = document.getElementById('smtp-test-result');
    if (testResult) testResult.hidden = true;
}

export function isShareModalOpen() {
    const modal = document.getElementById('share-email-modal');
    return modal && !modal.hidden;
}

function formatBytes(bytes) {
    if (!bytes || isNaN(bytes)) return '';
    if (bytes < 1024) return bytes + ' B';
    const kb = bytes / 1024;
    if (kb < 1024) return kb.toFixed(1) + ' KB';
    const mb = kb / 1024;
    return mb.toFixed(1) + ' MB';
}

function updateSendButtonLabel() {
    const sendBtn = document.getElementById('share-send-btn');
    const linkCheck = document.getElementById('share-send-as-link-check');
    if (!sendBtn) return;

    const isLink = linkCheck && linkCheck.checked;
    const labelSpan = sendBtn.querySelector('span');
    if (labelSpan) {
        labelSpan.textContent = isLink ? 'Send Link via Email' : 'Send Email';
    }
}

async function updateFileBadge() {
    const pillName = document.getElementById('share-pill-filename');
    const pillSize = document.getElementById('share-pill-filesize');
    const sizeWarning = document.getElementById('share-size-warning');
    const sizeText = document.getElementById('share-size-text');
    const linkCheck = document.getElementById('share-send-as-link-check');

    if (pillName) pillName.textContent = activeFilename || 'Score.pdf';
    if (pillSize) pillSize.textContent = '';
    if (sizeWarning) sizeWarning.hidden = true;

    if (!activeFilePath) return;

    try {
        const fileUrl = api.getFileUrl(activeFilePath);
        const res = await fetch(fileUrl, { method: 'HEAD' });
        const len = res.headers.get('content-length');
        if (len) {
            const bytes = parseInt(len, 10);
            const formatted = formatBytes(bytes);
            if (pillSize) pillSize.textContent = `• ${formatted}`;

            // Check if file is large (> 18 MB, which exceeds 25 MB with base64 overhead)
            if (bytes > 18.5 * 1024 * 1024) {
                if (sizeWarning) sizeWarning.hidden = false;
                if (sizeText) sizeText.textContent = formatted;
            } else {
                if (sizeWarning) sizeWarning.hidden = true;
            }
            if (linkCheck) {
                linkCheck.checked = false;
                updateSendButtonLabel();
            }
        }
    } catch (e) {
        // Non-critical, ignore
    }
}

function updateDefaultSubjectAndMessage() {
    const subjectInput = document.getElementById('share-subject-input');
    const messageInput = document.getElementById('share-message-input');

    const composer = activeScore?.composer ? `${activeScore.composer} — ` : '';
    const title = activeScore?.title || activeFilename || 'Score';
    const part = activeFilename ? ` (${activeFilename})` : '';

    if (subjectInput) {
        subjectInput.value = `Score: ${composer}${title}${part}`;
    }

    if (messageInput) {
        messageInput.value = `Hi,\n\nPlease find attached the score for ${composer}${title}.\n\nSent from Score Viewer`;
    }
}

function updateSmtpStatus() {
    const warning = document.getElementById('share-smtp-warning');
    const sendBtn = document.getElementById('share-send-btn');

    const isConfigured = smtpSettings && smtpSettings.configured;
    if (warning) warning.hidden = isConfigured;
    if (sendBtn) {
        if (!isConfigured) {
            sendBtn.classList.remove('btn-primary');
            sendBtn.classList.add('btn-ghost');
            sendBtn.title = 'Configure SMTP settings to send directly from Score Viewer';
        } else {
            sendBtn.classList.add('btn-primary');
            sendBtn.classList.remove('btn-ghost');
            sendBtn.title = 'Send PDF via Email';
        }
    }
}

function updateDeviceShareSupport() {
    const deviceBtn = document.getElementById('share-device-btn');
    if (!deviceBtn) return;

    // Check if navigator.share exists
    const hasShare = typeof navigator !== 'undefined' && typeof navigator.share === 'function';
    if (hasShare) {
        deviceBtn.hidden = false;
        // Check if on iOS / mobile / tablet to highlight it as primary
        const isMobileOrTablet = /iPad|iPhone|iPod|Android/i.test(navigator.userAgent) ||
            (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
        if (isMobileOrTablet) {
            deviceBtn.classList.add('primary-device');
        } else {
            deviceBtn.classList.remove('primary-device');
        }
    } else {
        deviceBtn.hidden = true;
    }
}

async function handleSendEmail() {
    const toInput = document.getElementById('share-to-input');
    const subjectInput = document.getElementById('share-subject-input');
    const messageInput = document.getElementById('share-message-input');
    const sendBtn = document.getElementById('share-send-btn');

    const to = (toInput?.value || '').trim();
    const subject = (subjectInput?.value || '').trim();
    const message = (messageInput?.value || '').trim();

    if (!to) {
        api.showToast('Please enter a recipient email address', 'error');
        toInput?.focus();
        return;
    }

    if (!activeFilePath) {
        api.showToast('No PDF file selected to share', 'error');
        return;
    }

    if (!smtpSettings || !smtpSettings.configured) {
        const proceed = confirm('SMTP email settings are not configured yet.\n\nWould you like to configure your SMTP settings now?');
        if (proceed) {
            switchTab('settings');
        }
        return;
    }

    // Save recipient to localStorage for convenience
    localStorage.setItem('score_viewer_last_share_email', to);

    const sendAsLink = Boolean(document.getElementById('share-send-as-link-check')?.checked);

    const originalText = sendBtn.innerHTML;
    sendBtn.disabled = true;
    sendBtn.innerHTML = sendAsLink ? '<span>Sending Link...</span>' : '<span>Sending Email...</span>';

    try {
        await api.sendEmailPdf({
            to,
            subject,
            message,
            filePath: activeFilePath,
            sendAsLink
        });
        closeShareModal();
    } catch (err) {
        // Error already toasted by api.js
    } finally {
        sendBtn.disabled = false;
        sendBtn.innerHTML = originalText;
    }
}

async function handleDeviceShare() {
    const subjectInput = document.getElementById('share-subject-input');
    const messageInput = document.getElementById('share-message-input');
    const deviceBtn = document.getElementById('share-device-btn');

    const subject = subjectInput?.value || activeFilename || 'Score';
    const message = messageInput?.value || '';

    if (!activeFilePath) {
        api.showToast('No PDF file available to share', 'error');
        return;
    }

    const originalHtml = deviceBtn.innerHTML;
    deviceBtn.disabled = true;
    deviceBtn.innerHTML = '<span>Preparing...</span>';

    try {
        const fileUrl = api.getFileUrl(activeFilePath);
        const response = await fetch(fileUrl);
        if (!response.ok) throw new Error('Failed to fetch PDF file');
        const blob = await response.blob();
        const file = new File([blob], activeFilename || 'score.pdf', { type: 'application/pdf' });

        if (navigator.canShare && !navigator.canShare({ files: [file] })) {
            // Fallback to text/URL share if file sharing is not supported by this browser
            await navigator.share({
                title: subject,
                text: message,
                url: window.location.origin + fileUrl
            });
        } else {
            await navigator.share({
                files: [file],
                title: subject,
                text: message
            });
        }
    } catch (err) {
        if (err.name !== 'AbortError') {
            api.showToast(`Share failed: ${err.message}`, 'error');
        }
    } finally {
        deviceBtn.disabled = false;
        deviceBtn.innerHTML = originalHtml;
    }
}

function handleMailto() {
    const toInput = document.getElementById('share-to-input');
    const subjectInput = document.getElementById('share-subject-input');
    const messageInput = document.getElementById('share-message-input');

    const to = (toInput?.value || '').trim();
    const subject = (subjectInput?.value || '').trim();
    let message = (messageInput?.value || '').trim();

    // Append download link hint to message body
    if (activeFilePath) {
        const fileUrl = window.location.origin + api.getFileUrl(activeFilePath);
        message += `\n\nLink to Score: ${fileUrl}`;
    }

    const mailtoUrl = `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(message)}`;
    window.location.href = mailtoUrl;
}

function handleDownload() {
    if (!activeFilePath) return;
    const url = api.getFileUrl(activeFilePath);
    const a = document.createElement('a');
    a.href = url;
    a.download = activeFilename || 'score.pdf';
    document.body.appendChild(a);
    a.click();
    a.remove();
}

function loadSettingsIntoForm() {
    if (!smtpSettings) return;

    const hostInput = document.getElementById('smtp-host-input');
    const portInput = document.getElementById('smtp-port-input');
    const secSelect = document.getElementById('smtp-security-select');
    const fromEmailInput = document.getElementById('smtp-from-email-input');
    const fromNameInput = document.getElementById('smtp-from-name-input');
    const userInput = document.getElementById('smtp-user-input');
    const pwInput = document.getElementById('smtp-password-input');

    if (hostInput) hostInput.value = smtpSettings.host || '';
    if (portInput) portInput.value = smtpSettings.port || 587;
    if (secSelect) secSelect.value = smtpSettings.security || 'tls';
    if (fromEmailInput) fromEmailInput.value = smtpSettings.from_email || '';
    if (fromNameInput) fromNameInput.value = smtpSettings.from_name || 'Score Viewer';
    if (userInput) userInput.value = smtpSettings.username || '';
    if (pwInput) {
        pwInput.value = '';
        pwInput.placeholder = smtpSettings.has_password ? '•••••••• (Preserved if blank)' : 'Enter password';
    }

    // Determine preset match
    const presetSelect = document.getElementById('smtp-preset-select');
    if (presetSelect) {
        const h = (smtpSettings.host || '').toLowerCase();
        if (h.includes('gmail.com')) presetSelect.value = 'gmail';
        else if (h.includes('office365.com') || h.includes('outlook.com')) presetSelect.value = 'outlook';
        else if (h.includes('mail.me.com') || h.includes('icloud.com')) presetSelect.value = 'icloud';
        else if (h.includes('yahoo.com')) presetSelect.value = 'yahoo';
        else presetSelect.value = 'custom';
        updatePresetHelp(presetSelect.value);
    }
}

function applyPreset(presetKey) {
    const preset = PRESETS[presetKey];
    if (!preset) return;

    const hostInput = document.getElementById('smtp-host-input');
    const portInput = document.getElementById('smtp-port-input');
    const secSelect = document.getElementById('smtp-security-select');

    if (preset.host) {
        if (hostInput) hostInput.value = preset.host;
        if (portInput) portInput.value = preset.port;
        if (secSelect) secSelect.value = preset.security;
    }
    updatePresetHelp(presetKey);
}

function updatePresetHelp(presetKey) {
    const helpBox = document.getElementById('smtp-preset-help');
    const preset = PRESETS[presetKey];
    if (helpBox) {
        if (preset && preset.help) {
            helpBox.textContent = preset.help;
            helpBox.hidden = false;
        } else {
            helpBox.hidden = true;
        }
    }
}

async function handleTestConnection() {
    const testBtn = document.getElementById('smtp-test-btn');
    const resultBox = document.getElementById('smtp-test-result');

    const host = (document.getElementById('smtp-host-input')?.value || '').trim();
    const port = parseInt(document.getElementById('smtp-port-input')?.value || '587', 10);
    const security = document.getElementById('smtp-security-select')?.value || 'tls';
    const username = (document.getElementById('smtp-user-input')?.value || '').trim();
    const password = document.getElementById('smtp-password-input')?.value || '';

    if (!host) {
        api.showToast('Please enter an SMTP host', 'error');
        return;
    }

    const originalText = testBtn.innerHTML;
    testBtn.disabled = true;
    testBtn.innerHTML = '<span>Testing...</span>';
    if (resultBox) resultBox.hidden = true;

    try {
        const res = await api.testEmailSettings({
            host,
            port,
            security,
            username,
            password
        });
        if (resultBox) {
            resultBox.hidden = false;
            resultBox.className = 'share-test-result success';
            resultBox.innerHTML = `✓ ${escapeHtml(res.message || 'Connection successful!')}`;
        }
    } catch (err) {
        if (resultBox) {
            resultBox.hidden = false;
            resultBox.className = 'share-test-result error';
            resultBox.innerHTML = `✕ ${escapeHtml(err.message || 'Connection failed')}`;
        }
    } finally {
        testBtn.disabled = false;
        testBtn.innerHTML = originalText;
    }
}

async function handleSaveSettings() {
    const saveBtn = document.getElementById('smtp-save-btn');

    const host = (document.getElementById('smtp-host-input')?.value || '').trim();
    const port = parseInt(document.getElementById('smtp-port-input')?.value || '587', 10);
    const security = document.getElementById('smtp-security-select')?.value || 'tls';
    const from_email = (document.getElementById('smtp-from-email-input')?.value || '').trim();
    const from_name = (document.getElementById('smtp-from-name-input')?.value || '').trim() || 'Score Viewer';
    const username = (document.getElementById('smtp-user-input')?.value || '').trim();
    const password = document.getElementById('smtp-password-input')?.value || '';

    if (!host) {
        api.showToast('SMTP host is required', 'error');
        return;
    }
    if (!from_email) {
        api.showToast('Sender email (From) is required', 'error');
        return;
    }

    const originalText = saveBtn.innerHTML;
    saveBtn.disabled = true;
    saveBtn.innerHTML = '<span>Saving...</span>';

    try {
        const saved = await api.saveEmailSettings({
            host,
            port,
            security,
            from_email,
            from_name,
            username,
            password
        });
        smtpSettings = saved;
        updateSmtpStatus();
        switchTab('send');
    } catch (err) {
        // Handled by api.js toast
    } finally {
        saveBtn.disabled = false;
        saveBtn.innerHTML = originalText;
    }
}

function escapeHtml(unsafe) {
    if (!unsafe) return '';
    return String(unsafe)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function escapeAttr(unsafe) {
    if (!unsafe) return '';
    return String(unsafe)
        .replace(/&/g, "&amp;")
        .replace(/"/g, "&quot;");
}
