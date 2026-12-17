import { useEffect, useRef } from 'react';
import L from 'leaflet';

export default function LeafletMap({
  center = [8.697, 76.815],
  zoom = 15,
  heightClass = 'h-56',
  interactivePin = false,
  pinPosition = null,
  onPinChange = null,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const pinMarkerRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, { center, zoom, zoomControl: true });
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);
    mapRef.current = map;

    if (interactivePin && onPinChange) {
      map.on('click', (e) => {
        onPinChange(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
      });
    }

    return () => {
      map.remove();
      mapRef.current = null;
      pinMarkerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !interactivePin || !pinPosition) return;
    const [lat, lng] = pinPosition;
    if (!pinMarkerRef.current) {
      const marker = L.circleMarker([lat, lng], {
        radius: 9,
        color: '#0f766e',
        weight: 3,
        fillColor: '#14b8a6',
        fillOpacity: 0.9,
      }).addTo(map);
      marker.bindTooltip('Incident Pin (click map to adjust)');
      pinMarkerRef.current = marker;
    } else {
      pinMarkerRef.current.setLatLng([lat, lng]);
    }
    map.panTo([lat, lng], { animate: true });
  }, [interactivePin, pinPosition]);

  return <div ref={containerRef} className={`w-full ${heightClass} rounded-xl border border-slate-200 overflow-hidden`} />;
}
