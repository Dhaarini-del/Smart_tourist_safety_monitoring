// Path: static/js/map_data_service.js

/**
 * =========================================================
 * DESTINATION AND RISK DATA UTILITIES
 * =========================================================
 * Provides functions to access point-of-interest data and determine
 * marker styles based on safety risk scores.
 */

const DESTINATIONS_DATA = [
    {
        "id": "POI_001",
        "name": "Old Market Square",
        "lat": 12.9721,
        "lng": 77.5933,
        "risk_score": 3,
        "description": "High foot traffic area. Elevated risk of pickpocketing after sunset. Recent police advisory."
    },
    {
        "id": "POI_002",
        "name": "Botanical Gardens Entrance",
        "lat": 12.9650,
        "lng": 77.5855,
        "risk_score": 1,
        "description": "Generally safe during daylight hours. Staffed security presence is high."
    },
    {
        "id": "POI_003",
        "name": "City Museum of Art",
        "lat": 12.9780,
        "lng": 77.6050,
        "risk_score": 0,
        "description": "Very low risk, monitored area. Close proximity to police station."
    },
    {
        "id": "POI_004",
        "name": "Northern Industrial Bypass",
        "lat": 13.0100,
        "lng": 77.6200,
        "risk_score": 4,
        "description": "Very high risk due to ongoing construction and poor lighting. Tourists should avoid this route."
    },
    {
        "id": "POI_005",
        "name": "Central Railway Station",
        "lat": 12.9605,
        "lng": 77.5750,
        "risk_score": 2,
        "description": "Moderate risk, typical for transit hubs. Be cautious of unsolicited help or scams."
    }
];

/**
 * Fetches all destination data points (mock asynchronous fetch).
 * @returns {Promise<Array<Object>>} An array of destination objects.
 */
function fetchDestinationData() {
    // In a real Flask app, this would be an actual fetch call to a backend API.
    return new Promise(resolve => {
        setTimeout(() => resolve(DESTINATIONS_DATA), 100);
    });
}

/**
 * Determines the Google Maps marker icon based on the risk score (0-4).
 * @param {number} riskScore The risk score.
 * @returns {string} The URL for the map icon.
 */
function getRiskMarkerIcon(riskScore) {
    if (riskScore >= 4) {
        return 'http://maps.google.com/mapfiles/ms/icons/red-dot.png';     // Critical
    } else if (riskScore === 3) {
        return 'http://maps.google.com/mapfiles/ms/icons/orange-dot.png';  // High
    } else if (riskScore === 2) {
        return 'http://maps.google.com/mapfiles/ms/icons/yellow-dot.png';  // Moderate
    } else {
        return 'http://maps.google.com/mapfiles/ms/icons/green-dot.png';  // Low/Safe
    }
}

// Export functions to the global scope for use in HTML templates
window.fetchDestinationData = fetchDestinationData;
window.getRiskMarkerIcon = getRiskMarkerIcon;