// openopus.js
// Interacts with the OpenOpus API to fetch classical music metadata

export async function searchComposerAndWorks(composerName, workTitle) {
    if (!composerName || !workTitle) {
        throw new Error("Both composer and title are required for auto-fill.");
    }
    
    // 1. Fetch composer
    const compUrl = `https://api.openopus.org/composer/list/search/${encodeURIComponent(composerName)}.json`;
    const compRes = await fetch(compUrl);
    const compData = await compRes.json();
    
    if (!compData.composers || compData.composers.length === 0) {
        throw new Error(`Composer "${composerName}" not found in OpenOpus database.`);
    }
    
    const composer = compData.composers[0];
    
    // 2. Fetch works
    const workUrl = `https://api.openopus.org/work/list/composer/${composer.id}/genre/all/search/${encodeURIComponent(workTitle)}.json`;
    const workRes = await fetch(workUrl);
    const workData = await workRes.json();
    
    if (!workData.works || workData.works.length === 0) {
        throw new Error(`No works found matching "${workTitle}" for ${composer.name}.`);
    }
    
    return {
        composer: composer,
        works: workData.works
    };
}

/**
 * Attempts to parse a standard OpenOpus title into discrete metadata fields.
 * Example: "Piano Sonata no. 14 in C sharp minor, op. 27 no. 2, \"Moonlight\""
 */
export function parseWorkTitle(fullTitle) {
    const result = {
        title: fullTitle,
        type: '',
        key: '',
        catalog_label: '',
        catalog_number: '',
        subtitle: ''
    };
    
    // Extract subtitle in quotes if present
    const subtitleMatch = fullTitle.match(/,\s*"([^"]+)"$/);
    if (subtitleMatch) {
        result.subtitle = subtitleMatch[1];
        fullTitle = fullTitle.replace(subtitleMatch[0], ''); // remove from parsing string
        result.title = result.subtitle; // Usually the subtitle is the popular name we want as title
    }
    
    // Split by commas
    const parts = fullTitle.split(',').map(s => s.trim());
    
    if (parts.length > 0) {
        // First part is usually type and key: "Piano Sonata no. 14 in C sharp minor"
        const typeKeyPart = parts[0];
        const inMatch = typeKeyPart.match(/(.+?)\s+in\s+([A-G][a-z-A-Z\s]+)$/);
        
        if (inMatch) {
            result.type = inMatch[1].trim();
            result.key = inMatch[2].trim();
        } else {
            result.type = typeKeyPart;
        }
        
        // If we extracted a subtitle, let's keep the type as part of the details
        if (result.subtitle) {
            // We use subtitle as main title, but keep type around
        } else {
            result.title = result.type; // "Piano Sonata no. 14"
        }
    }
    
    // Look for catalog in remaining parts
    for (let i = 1; i < parts.length; i++) {
        const part = parts[i];
        const catMatch = part.match(/^(op\.|bwv|rv|k\.|hob\.|d\.|hwv|twv|woo)\s+(.+)$/i);
        if (catMatch) {
            // Capitalize first letter of label
            let label = catMatch[1].toLowerCase();
            label = label.charAt(0).toUpperCase() + label.slice(1);
            if (label === 'Woo') label = 'WoO';
            
            result.catalog_label = label;
            result.catalog_number = catMatch[2].trim();
        }
    }
    
    return result;
}
