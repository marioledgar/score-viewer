// shortcuts.js

export function initShortcuts({ onSearch, onEscape, onToggleTheme, onNewScore, onPrevPage, onNextPage, onTogglePlaylist }) {
    document.addEventListener('keydown', (e) => {
        // Don't trigger if user is typing in an input
        const inInput = e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA';
        
        if (e.key === '/') {
            if (!inInput) {
                e.preventDefault();
                onSearch();
            }
        } else if (e.key === 'Escape') {
            onEscape();
        } else if (e.key.toLowerCase() === 't') {
            if (!inInput) {
                onToggleTheme();
            }
        } else if (e.key.toLowerCase() === 'n') {
            if (!inInput) {
                onNewScore();
            }
        } else if (e.key.toLowerCase() === 'p') {
            if (!inInput && onTogglePlaylist) {
                onTogglePlaylist();
            }
        } else if (e.key === 'ArrowLeft') {
            if (!inInput) {
                onPrevPage();
            }
        } else if (e.key === 'ArrowRight') {
            if (!inInput) {
                onNextPage();
            }
        }
    });
}
