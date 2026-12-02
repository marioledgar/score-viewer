// search.js

export function initSearch(onSearchCallback) {
    const searchInput = document.getElementById('search-input');
    const clearBtn = document.getElementById('search-clear');
    
    let debounceTimer;
    
    searchInput.addEventListener('input', (e) => {
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
            onSearchCallback(e.target.value);
        }, 250);
    });
    
    clearBtn.addEventListener('click', () => {
        searchInput.value = '';
        searchInput.focus();
        onSearchCallback('');
    });
}
