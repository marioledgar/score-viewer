// palette.js

let isPaletteOpen = false;
let items = [];
let selectedIndex = 0;

export function initPalette(globalActions, getScores, getPlaylists, onSelectScore, onSelectPlaylist) {
    const overlay = document.getElementById('palette-overlay');
    const input = document.getElementById('palette-input');
    const resultsContainer = document.getElementById('palette-results');
    
    if (!overlay || !input || !resultsContainer) return;
    
    // Global shortcut Ctrl+K or Cmd+K
    document.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
            e.preventDefault();
            if (isPaletteOpen) {
                closePalette();
            } else {
                openPalette();
            }
        }
    });
    
    // Close on escape or clicking outside
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && isPaletteOpen) {
            e.stopPropagation(); // prevent closing other modals
            closePalette();
        }
    });
    
    overlay.addEventListener('click', (e) => {
        if (e.target === overlay) closePalette();
    });
    
    // Input handling
    input.addEventListener('input', () => {
        renderResults(input.value);
    });
    
    // Keyboard navigation
    input.addEventListener('keydown', (e) => {
        if (items.length === 0) return;
        
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            selectedIndex = (selectedIndex + 1) % items.length;
            updateSelection();
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            selectedIndex = (selectedIndex - 1 + items.length) % items.length;
            updateSelection();
        } else if (e.key === 'Enter') {
            e.preventDefault();
            executeItem(items[selectedIndex]);
        }
    });
    
    function openPalette() {
        isPaletteOpen = true;
        overlay.hidden = false;
        input.value = '';
        renderResults('');
        input.focus();
    }
    
    function closePalette() {
        isPaletteOpen = false;
        overlay.hidden = true;
        input.blur();
    }
    
    function executeItem(item) {
        closePalette();
        if (item.type === 'action') {
            globalActions[item.action]();
        } else if (item.type === 'score') {
            onSelectScore(item.data);
        } else if (item.type === 'playlist') {
            onSelectPlaylist(item.data);
        }
    }
    
    function updateSelection() {
        const els = resultsContainer.querySelectorAll('.palette-item');
        els.forEach((el, idx) => {
            if (idx === selectedIndex) {
                el.classList.add('selected');
                el.scrollIntoView({ block: 'nearest' });
            } else {
                el.classList.remove('selected');
            }
        });
    }
    
    function renderResults(query) {
        query = query.toLowerCase();
        items = [];
        
        // 1. Static Actions
        const actions = [
            { id: 'action_new', title: 'New Score', subtitle: 'Command', type: 'action', action: 'onNewScore', icon: '+' },
            { id: 'action_new_playlist', title: 'New Playlist', subtitle: 'Command', type: 'action', action: 'onNewPlaylist', icon: '📁' },
            { id: 'action_theme', title: 'Toggle Theme', subtitle: 'Command', type: 'action', action: 'onToggleTheme', icon: '🌗' },
            { id: 'action_view', title: 'Toggle View (List/Grid)', subtitle: 'Command', type: 'action', action: 'onToggleView', icon: '▤' },
            { id: 'action_rescan', title: 'Rescan Library', subtitle: 'Command', type: 'action', action: 'onRescan', icon: '↻' },
            { id: 'action_email_settings', title: 'Email & SMTP Settings', subtitle: 'Command', type: 'action', action: 'onEmailSettings', icon: '✉️' }
        ];
        
        items.push(...actions.filter(a => fuzzyMatch(a.title, query)));
        
        // 2. Playlists
        const playlists = getPlaylists() || [];
        playlists.forEach(pl => {
            if (fuzzyMatch(pl.name, query)) {
                items.push({
                    id: `playlist_${pl.name}`,
                    title: pl.name,
                    subtitle: `Playlist • ${pl.count} scores`,
                    type: 'playlist',
                    data: pl.name,
                    icon: '📁'
                });
            }
        });
        
        // 3. Scores (limit to top 15 matches to keep it fast)
        const scores = getScores() || [];
        let scoreMatches = 0;
        for (let s of scores) {
            const titleMatch = fuzzyMatch(s.title, query);
            const compMatch = fuzzyMatch(s.composer || '', query);
            
            if (titleMatch || compMatch) {
                items.push({
                    id: `score_${s.id}`,
                    title: s.title,
                    subtitle: `Score • ${s.composer || 'Unknown Composer'}`,
                    type: 'score',
                    data: s,
                    icon: '♪'
                });
                scoreMatches++;
                if (scoreMatches > 15) break;
            }
        }
        
        selectedIndex = 0;
        
        if (items.length === 0) {
            resultsContainer.innerHTML = '<div style="padding: 16px; text-align: center; color: var(--text-muted);">No results found.</div>';
            return;
        }
        
        resultsContainer.innerHTML = items.map((item, idx) => `
            <div class="palette-item ${idx === 0 ? 'selected' : ''}" data-idx="${idx}">
                <div class="palette-item-icon">${item.icon}</div>
                <div class="palette-item-content">
                    <div class="palette-item-title">${escapeHtml(item.title)}</div>
                    <div class="palette-item-subtitle">${escapeHtml(item.subtitle)}</div>
                </div>
            </div>
        `).join('');
        
        // Add click listeners
        resultsContainer.querySelectorAll('.palette-item').forEach(el => {
            el.addEventListener('click', () => {
                const idx = parseInt(el.dataset.idx);
                executeItem(items[idx]);
            });
            el.addEventListener('mouseenter', () => {
                selectedIndex = parseInt(el.dataset.idx);
                updateSelection();
            });
        });
    }
}

function fuzzyMatch(str, pattern) {
    if (!pattern) return true;
    pattern = pattern.toLowerCase();
    str = str.toLowerCase();
    let patternIdx = 0;
    let strIdx = 0;
    while (patternIdx < pattern.length && strIdx < str.length) {
        if (pattern[patternIdx] === str[strIdx]) {
            patternIdx++;
        }
        strIdx++;
    }
    return patternIdx === pattern.length;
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
