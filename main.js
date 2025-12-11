/**
 * =========================================================
 * CORE MAP AND UTILITY FUNCTIONS (Centralized)
 * =========================================================
 * This script contains reusable functions for map initialization
 * and common front-end behaviors across the application.
 *
 * NOTE: The API_KEY must be defined in the HTML file where this script is loaded.
 */

// Global map variable
let appMap = null;
let currentMarkers = [];
// Default center: Bengaluru
let userLocation = { lat: 12.9716, lng: 77.5946 };

/**
 * Initializes the Google Map for any given container.
 * @param {string} mapId The DOM ID of the map container (e.g., 'tourist-map', 'admin-map').
 * @param {Object} center The initial center coordinates {lat, lng}.
 * @param {boolean} enableClickPin If true, adds a marker on click and returns coordinates.
 * @returns {google.maps.Map | null} The initialized map instance or null if API is missing.
 */
function initializeGoogleMap(mapId, center, enableClickPin = false) {
    if (typeof google === 'undefined' || typeof google.maps === 'undefined') {
        console.error("Google Maps API not loaded. Check your API key and script tag.");
        return null;
    }

    appMap = new google.maps.Map(document.getElementById(mapId), {
        zoom: 12,
        center: center,
        mapId: 'DEMO_MAP_ID', // Replace with a real Map ID if using advanced styles
        disableDefaultUI: false,
    });

    // Attempt to get user's current location on load
    if (navigator.geolocation) {
        navigator.geolocation.getCurrentPosition(
            (position) => {
                userLocation = {
                    lat: position.coords.latitude,
                    lng: position.coords.longitude,
                };
                appMap.setCenter(userLocation);
                addMarker(userLocation, appMap, "Your Current Location", 'http://maps.google.com/mapfiles/ms/icons/purple-dot.png');
            },
            (error) => {
                console.warn('Geolocation failed:', error.message);
            }
        );
    }

    if (enableClickPin) {
        let clickMarker = null;
        appMap.addListener("click", (mapsMouseEvent) => {
            const lat = mapsMouseEvent.latLng.lat();
            const lng = mapsMouseEvent.latLng.lng();

            // Update form fields (assumes 'lat' and 'lng' inputs exist)
            const latInput = document.getElementById('lat-input') || document.getElementById('lat');
            const lngInput = document.getElementById('lng-input') || document.getElementById('lng');

            if (latInput) latInput.value = lat.toFixed(6);
            if (lngInput) lngInput.value = lng.toFixed(6);

            // Add/Move the visual pin
            if (clickMarker) {
                clickMarker.setPosition(mapsMouseEvent.latLng);
            } else {
                clickMarker = addMarker(
                    mapsMouseEvent.latLng,
                    appMap,
                    "Selected Location",
                    'http://maps.google.com/mapfiles/ms/icons/yellow-dot.png'
                );
            }
            // Update global user location proxy (useful for SOS features)
            window.userLocation = { lat, lng };
        });
    }

    return appMap;
}

/**
 * Adds a single marker to the map.
 */
function addMarker(position, mapInstance, title, iconUrl) {
    return new google.maps.Marker({
        position: position,
        map: mapInstance,
        title: title,
        icon: iconUrl
    });
}

/**
 * Removes all current markers from the map.
 */
function clearMarkers() {
    currentMarkers.forEach(marker => marker.setMap(null));
    currentMarkers = [];
}

/**
 * Displays a custom message box instead of using alert().
 */
function showMessage(text, bgColor, duration = 3000) {
    const messageBox = document.createElement('div');
    messageBox.className = `fixed top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2 ${bgColor} text-white p-6 rounded-xl shadow-2xl z-50 text-lg font-semibold transition-opacity duration-300 opacity-0`;
    messageBox.textContent = text;
    document.body.appendChild(messageBox);

    // Fade in
    setTimeout(() => {
        messageBox.style.transition = 'opacity 0.3s ease-in-out';
        messageBox.style.opacity = '1';
    }, 10);

    // Fade out and remove
    setTimeout(() => {
        messageBox.style.opacity = '0';
        setTimeout(() => messageBox.remove(), 300);
    }, duration);
}

// Attach the core functions to the global window object
window.initializeGoogleMap = initializeGoogleMap;
window.addMarker = addMarker;
window.clearMarkers = clearMarkers;
window.showMessage = showMessage;
window.userLocation = userLocation;