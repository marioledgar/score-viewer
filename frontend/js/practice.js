import { savePracticeSession, showToast } from './api.js';

let activeScore = null;
let startedAt = null;
let timerHandle = null;

export function initPractice() {
    document.getElementById('practice-close').addEventListener('click', closePractice);
    document.getElementById('practice-overlay').addEventListener('click', (event) => {
        if (event.target.id === 'practice-overlay') closePractice();
    });
    document.getElementById('practice-start').addEventListener('click', startTimer);
    document.getElementById('practice-save').addEventListener('click', finishSession);
}

export function openPractice(score) {
    activeScore = score;
    startedAt = null;
    clearInterval(timerHandle);

    document.getElementById('practice-title').textContent = score.title || 'Untitled score';
    document.getElementById('practice-composer').textContent = score.composer || '';
    document.getElementById('practice-tempo').value = '';
    document.getElementById('practice-passage').value = '';
    document.getElementById('practice-notes').value = '';
    document.getElementById('practice-timer').textContent = '00:00';
    document.getElementById('practice-status').textContent = 'Start the timer when you begin. Save when you finish.';
    document.getElementById('practice-start').disabled = false;
    document.getElementById('practice-save').disabled = true;
    populateSelect('practice-movement', score.movements || [], movementLabel, 'Whole work');
    populateSelect('practice-part', [...new Set((score.files || []).map(file => file.label).filter(Boolean))], value => value, 'All parts');
    renderHistory(score.practice_sessions || []);
    document.getElementById('practice-overlay').hidden = false;
    document.getElementById('practice-movement').focus();
}

export function isPracticeOpen() {
    return !document.getElementById('practice-overlay').hidden;
}

function populateSelect(id, values, label, fallback) {
    const select = document.getElementById(id);
    select.replaceChildren();
    const empty = document.createElement('option');
    empty.value = '';
    empty.textContent = fallback;
    select.appendChild(empty);
    values.forEach(value => {
        const option = document.createElement('option');
        option.value = label(value);
        option.textContent = label(value);
        select.appendChild(option);
    });
}

function movementLabel(movement) {
    const number = movement.number ? `${movement.number}. ` : '';
    return `${number}${movement.title || 'Untitled movement'}`.trim();
}

function startTimer() {
    if (startedAt) return;
    startedAt = Date.now();
    document.getElementById('practice-start').disabled = true;
    document.getElementById('practice-save').disabled = false;
    document.getElementById('practice-status').textContent = 'Timer running. Finish and save your session when you’re done.';
    timerHandle = setInterval(updateTimer, 1000);
    updateTimer();
}

function updateTimer() {
    if (!startedAt) return;
    const totalSeconds = Math.floor((Date.now() - startedAt) / 1000);
    const minutes = Math.floor(totalSeconds / 60).toString().padStart(2, '0');
    const seconds = (totalSeconds % 60).toString().padStart(2, '0');
    document.getElementById('practice-timer').textContent = `${minutes}:${seconds}`;
}

async function finishSession() {
    if (!activeScore || !startedAt) return;
    const durationSeconds = Math.max(1, Math.floor((Date.now() - startedAt) / 1000));
    const tempo = Number(document.getElementById('practice-tempo').value);
    const session = {
        date: new Date(startedAt).toISOString(),
        duration_seconds: durationSeconds,
        movement: document.getElementById('practice-movement').value,
        part: document.getElementById('practice-part').value,
        tempo_bpm: tempo > 0 ? tempo : null,
        passage: document.getElementById('practice-passage').value.trim(),
        notes: document.getElementById('practice-notes').value.trim()
    };

    const saveButton = document.getElementById('practice-save');
    saveButton.disabled = true;
    saveButton.textContent = 'Saving…';
    try {
        const result = await savePracticeSession(activeScore.id, session);
        activeScore.practice_sessions = result.practice_sessions || [...(activeScore.practice_sessions || []), session];
        renderHistory(activeScore.practice_sessions);
        showToast('Practice session saved', 'success');
        startedAt = null;
        clearInterval(timerHandle);
        document.getElementById('practice-status').textContent = 'Session saved. Start another when you’re ready.';
        document.getElementById('practice-start').disabled = false;
        document.getElementById('practice-timer').textContent = '00:00';
    } catch (error) {
        saveButton.disabled = false;
    } finally {
        saveButton.textContent = 'Finish & save';
    }
}

function renderHistory(sessions) {
    const container = document.getElementById('practice-history-list');
    container.replaceChildren();
    const recent = [...sessions].sort((a, b) => new Date(b.date) - new Date(a.date)).slice(0, 5);
    if (!recent.length) {
        const empty = document.createElement('p');
        empty.className = 'practice-empty';
        empty.textContent = 'Your saved sessions will appear here.';
        container.appendChild(empty);
        return;
    }

    recent.forEach(session => {
        const row = document.createElement('article');
        row.className = 'practice-history-row';
        const date = document.createElement('time');
        date.dateTime = session.date;
        date.textContent = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(session.date));
        const summary = document.createElement('p');
        const duration = Math.max(1, Math.round((session.duration_seconds || 0) / 60));
        summary.textContent = [
            `${duration} min`, session.movement, session.part,
            session.tempo_bpm ? `${session.tempo_bpm} BPM` : '', session.passage
        ].filter(Boolean).join(' · ');
        row.append(date, summary);
        if (session.notes) {
            const note = document.createElement('p');
            note.className = 'practice-history-note';
            note.textContent = session.notes;
            row.appendChild(note);
        }
        container.appendChild(row);
    });
}

function closePractice() {
    if (startedAt && !window.confirm('Discard this unsaved practice session?')) return;
    clearInterval(timerHandle);
    startedAt = null;
    activeScore = null;
    document.getElementById('practice-overlay').hidden = true;
}

export { closePractice };
