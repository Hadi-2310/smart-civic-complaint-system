import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Languages,
  Loader2,
  MapPin,
  Mic,
  MicOff,
  Navigation,
  Send,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../../api';
import { startWavRecording } from '../../utils/wavRecorder';
import LeafletMap from '../LeafletMap';

const WARDS = ['Ward 14', 'Ward Central', 'Ward 7', 'Ward 9', 'Ward 3'];
const MALAYALAM_RE = /[\u0D00-\u0D7F]/;

export default function SubmitComplaint({ user, onSubmitted }) {
  const [text, setText] = useState('');
  const [inputMode, setInputMode] = useState('text');
  const [voiceLang, setVoiceLang] = useState(() =>
    user?.preferred_language === 'Malayalam' ? 'ml-IN' : 'auto'
  );
  const [interimText, setInterimText] = useState('');
  const [transcribing, setTranscribing] = useState(false);
  const [lat, setLat] = useState(8.697);
  const [lng, setLng] = useState(76.815);
  const [ward, setWard] = useState('Ward 14');
  const [gpsStatus, setGpsStatus] = useState('Pin set via live GPS telemetry (±3m)');
  const [photos, setPhotos] = useState([]);
  const [preview, setPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [followupOpen, setFollowupOpen] = useState(false);
  const [followupData, setFollowupData] = useState(null);
  const [followupInput, setFollowupInput] = useState('');
  const [error, setError] = useState('');
  const [createdTicket, setCreatedTicket] = useState(null);

  const recognitionRef = useRef(null);
  const wavSessionRef = useRef(null);
  const isMalayalam = MALAYALAM_RE.test(text);

  useEffect(() => {
    if (text.trim().length < 8) {
      setPreview(null);
      return;
    }
    const timer = setTimeout(async () => {
      setPreviewLoading(true);
      try {
        const res = await api.previewTriage({ text, latitude: lat, longitude: lng });
        setPreview(res);
      } catch {
        setPreview(null);
      } finally {
        setPreviewLoading(false);
      }
    }, 600);
    return () => clearTimeout(timer);
  }, [text, lat, lng]);

  const handleUseGps = () => {
    if (!navigator.geolocation) {
      setGpsStatus('Browser GPS unavailable; tap map to place pin manually');
      return;
    }
    setGpsStatus('Acquiring GPS coordinates...');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLat(Number(pos.coords.latitude.toFixed(6)));
        setLng(Number(pos.coords.longitude.toFixed(6)));
        setGpsStatus(`Live GPS lock (±${Math.round(pos.coords.accuracy)}m)`);
      },
      () => setGpsStatus('GPS permission denied; adjust pin on map manually'),
      { enableHighAccuracy: true, timeout: 6000 }
    );
  };

  const stopAndTranscribeWav = async (langToUse) => {
    if (!wavSessionRef.current) return;
    setListening(false);
    setTranscribing(true);
    try {
      const wavBlob = await wavSessionRef.current.stop();
      wavSessionRef.current = null;
      const res = await api.transcribeAudio(wavBlob, langToUse);
      if (res?.transcript) {
        setText((prev) => `${prev ? `${prev} ` : ''}${res.transcript}`.slice(0, 500));
        setInputMode('voice');
      }
    } catch (err) {
      setError(err.message || 'Could not transcribe voice audio.');
    } finally {
      setTranscribing(false);
    }
  };

  const startWavFallback = async (langToUse) => {
    try {
      const session = await startWavRecording();
      wavSessionRef.current = session;
      setListening(true);
    } catch (err) {
      setListening(false);
      setError(err.message || 'Microphone access denied.');
    }
  };

  const startSpeechRecognition = (langCode, allowEnUsFallback = true) => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      startWavFallback(langCode);
      return;
    }

    const rec = new SpeechRec();
    rec.lang = langCode;
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    rec.onresult = (event) => {
      let finalChunk = '';
      let interimChunk = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const piece = event.results[i][0]?.transcript || '';
        if (event.results[i].isFinal) {
          finalChunk += `${piece} `;
        } else {
          interimChunk += piece;
        }
      }
      setInterimText(interimChunk.trim());
      if (finalChunk.trim()) {
        setText((prev) => `${prev ? `${prev} ` : ''}${finalChunk.trim()}`.slice(0, 500));
        setInputMode('voice');
      }
    };

    rec.onerror = (event) => {
      const code = event?.error;
      setInterimText('');
      recognitionRef.current = null;

      if (code === 'not-allowed' || code === 'service-not-allowed') {
        setListening(false);
        setError('Microphone permission denied. Please allow microphone access in browser settings.');
        return;
      }
      if (code === 'audio-capture') {
        setListening(false);
        setError('No microphone detected on this device.');
        return;
      }
      if (code === 'language-not-supported' && langCode === 'en-IN' && allowEnUsFallback) {
        startSpeechRecognition('en-US', false);
        return;
      }
      if (code === 'network' || code === 'language-not-supported') {
        // Fallback to server-side WAV transcription when browser speech engine fails
        startWavFallback(langCode);
        return;
      }
      setListening(false);
      if (code === 'no-speech') {
        setError('No speech detected. Speak closer to the mic or switch Voice Language.');
      } else {
        setError(`Voice capture error (${code || 'unknown'}). Please try again or type.`);
      }
    };

    rec.onend = () => {
      setInterimText('');
      setListening(false);
      recognitionRef.current = null;
    };

    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const toggleVoiceInput = async () => {
    setError('');
    if (listening) {
      if (recognitionRef.current) {
        recognitionRef.current.stop();
        recognitionRef.current = null;
        setInterimText('');
        setListening(false);
        return;
      }
      if (wavSessionRef.current) {
        await stopAndTranscribeWav(voiceLang);
        return;
      }
    }

    if (voiceLang === 'auto') {
      await startWavFallback('auto');
      return;
    }

    startSpeechRecognition(voiceLang, true);
  };

  const handleFileChange = (e) => {
    const selected = Array.from(e.target.files || []);
    setPhotos((prev) => [...prev, ...selected].slice(0, 3));
    e.target.value = '';
  };

  const submitWithOptionalClarification = async (clarificationText = '') => {
    const trimmed = text.trim();
    setSubmitting(true);
    setError('');
    try {
      const formData = new FormData();
      formData.append('text', trimmed);
      if (clarificationText) {
        formData.append('clarification', clarificationText);
      }
      formData.append('input_mode', inputMode);
      formData.append('latitude', String(lat));
      formData.append('longitude', String(lng));
      formData.append('ward', ward);
      photos.forEach((file) => formData.append('photos', file));

      const res = await api.submitComplaint(formData);
      setCreatedTicket(res);
      setFollowupOpen(false);
      setFollowupData(null);
      setFollowupInput('');
      setText('');
      setPhotos([]);
      setPreview(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const trimmed = text.trim();
    if (trimmed.length < 10 || trimmed.length > 500) {
      setError('Please describe the issue using between 10 and 500 characters.');
      return;
    }

    setSubmitting(true);
    try {
      const check = preview || (await api.previewTriage({ text: trimmed }));
      if (check?.needs_review && check?.followup_question) {
        setFollowupData(check);
        setFollowupOpen(true);
        setSubmitting(false);
        return;
      }
    } catch {
      // Proceed to direct submit if preview call fails
    }

    await submitWithOptionalClarification('');
  };

  return (
    <div className="max-w-xl mx-auto space-y-4 pb-8">
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs">
        <div className="flex items-center justify-between gap-2 mb-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-teal-700 bg-teal-50 px-2.5 py-1 rounded-full">
            <ShieldCheck className="w-3.5 h-3.5" /> Phase 2.1 • Intake &amp; NLP Classification
          </span>
          <span className="inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
            <Languages className="w-3.5 h-3.5 text-teal-600" />
            {isMalayalam ? 'Malayalam → En' : 'Auto-Detect: En / Ml'}
          </span>
        </div>
        <h2 className="text-xl font-bold text-slate-900">Submit a Complaint</h2>
        <p className="text-sm text-slate-500 mt-0.5">
          Text or voice input is translated, preprocessed with NLTK, and routed by our local Linear SVM.
        </p>
      </div>

      {createdTicket && (
        <div className="bg-teal-50 border border-teal-200 rounded-2xl p-4 space-y-3 shadow-xs">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-2.5">
              <CheckCircle2 className="w-5 h-5 text-teal-700 mt-0.5 shrink-0" />
              <div>
                <p className="text-sm font-semibold text-teal-950">Instant Ticket ID Issued</p>
                <p className="font-mono text-lg font-bold text-teal-700 mt-0.5">{createdTicket.ticket_no}</p>
                <p className="text-xs text-teal-800 mt-1">
                  Department: <strong>{createdTicket.department}</strong> • Confidence:{' '}
                  <strong>{Math.round(createdTicket.confidence * 100)}%</strong>
                  {createdTicket.needs_review ? ' (Queued for Manual Review)' : ''}
                </p>
              </div>
            </div>
            <button type="button" onClick={() => setCreatedTicket(null)} className="text-teal-700 p-1">
              <X className="w-4 h-4" />
            </button>
          </div>
          <button
            type="button"
            onClick={() => onSubmitted(createdTicket.ticket_no)}
            className="w-full py-2.5 px-4 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold"
          >
            View Intake Receipt →
          </button>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between">
            <label className="text-sm font-semibold text-slate-800">
              Describe the issue <span className="text-red-500">*</span>
            </label>
            <span className={`font-mono text-xs ${text.length > 480 ? 'text-amber-600' : 'text-slate-400'}`}>
              {text.length} / 500
            </span>
          </div>

          <textarea
            rows={4}
            maxLength={500}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Example: Large pothole near the school gate causing accidents (or type/speak in Malayalam)..."
            className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-sm focus:border-teal-600 focus:bg-white focus:outline-none"
          />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-slate-500">
              Samples:{' '}
              <button
                type="button"
                onClick={() => setText('Large pothole near the school gate, causing accidents.')}
                className="text-teal-700 hover:underline font-medium"
              >
                Pothole (En)
              </button>
              {' · '}
              <button
                type="button"
                onClick={() => setText('സ്കൂൾ ഗേറ്റിന് സമീപം റോഡിൽ വലിയ കുഴി അപകടം ഉണ്ടാക്കുന്നു')}
                className="text-teal-700 hover:underline font-medium"
              >
                Malayalam
              </button>
              {' · '}
              <button
                type="button"
                onClick={() => setText('Exposed live wire sparking near school entrance')}
                className="text-teal-700 hover:underline font-medium"
              >
                Live Wire
              </button>
            </span>

            <div className="flex items-center gap-2">
              <select
                value={voiceLang}
                disabled={listening || transcribing}
                onChange={(e) => setVoiceLang(e.target.value)}
                aria-label="Voice input language"
                className="rounded-xl border border-slate-300 bg-white px-2.5 py-2 text-xs font-medium text-slate-700"
              >
                <option value="auto">Auto (Ml / En)</option>
                <option value="ml-IN">Malayalam (ml-IN)</option>
                <option value="en-IN">English (en-IN)</option>
              </select>

              <button
                type="button"
                disabled={transcribing}
                onClick={toggleVoiceInput}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold cursor-pointer ${
                  listening
                    ? 'bg-red-600 text-white animate-pulse'
                    : 'bg-teal-700 hover:bg-teal-800 disabled:bg-teal-400 text-white'
                }`}
              >
                {transcribing ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" /> Transcribing...
                  </>
                ) : listening ? (
                  <>
                    <MicOff className="w-4 h-4" /> {wavSessionRef.current ? 'Stop & Transcribe' : 'Listening... (Stop)'}
                  </>
                ) : (
                  <>
                    <Mic className="w-4 h-4" /> Voice Input
                  </>
                )}
              </button>
            </div>
          </div>

          {interimText && (
            <div className="rounded-lg bg-teal-50 border border-teal-200 px-3 py-1.5 text-xs text-teal-800 italic">
              Hearing: {interimText}
            </div>
          )}

          {(previewLoading || preview) && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-teal-600" /> AI Automated Triage Routing
                </span>
                {previewLoading && <Loader2 className="w-3.5 h-3.5 animate-spin text-teal-600" />}
              </div>
              {preview && (
                <div className="space-y-1.5 text-xs">
                  <div className="flex items-center justify-between bg-white rounded-lg p-2.5 border border-slate-200">
                    <div>
                      <div className="text-slate-500">Predicted Department</div>
                      <div className="font-semibold text-slate-900">{preview.department_name}</div>
                    </div>
                    <div className="text-right">
                      <span className="font-mono font-bold text-teal-700">
                        {Math.round(preview.confidence * 100)}% conf
                      </span>
                      <div className="text-[11px] text-slate-400 font-mono">{preview.inference_ms} ms</div>
                    </div>
                  </div>
                  {preview.was_translated && (
                    <div className="bg-white rounded-lg p-2 border border-slate-200 text-slate-700">
                      <strong>Translated ({preview.language_detected} → En):</strong> {preview.translated_text}
                    </div>
                  )}
                  {preview.estimated_priority !== undefined && (
                    <div className="bg-white rounded-lg p-2 border border-slate-200 flex items-center justify-between gap-2">
                      <div>
                        <span className="text-slate-500">Severity: </span>
                        <strong className="text-slate-900">{preview.severity_band}</strong>
                        <div className="text-[11px] text-teal-700">{preview.location_reason}</div>
                      </div>
                      <span className="font-mono font-bold text-slate-900 shrink-0">
                        Est. {preview.estimated_priority}/100
                      </span>
                    </div>
                  )}
                  {preview.preprocessed_text && (
                    <div className="text-[11px] text-slate-500 font-mono truncate">
                      NLTK Lemmas: {preview.preprocessed_text}
                    </div>
                  )}
                  {preview.needs_review && (
                    <div className="rounded-lg bg-amber-50 border border-amber-200 p-2.5 space-y-2">
                      <div className="text-amber-800 font-semibold">
                        {preview.review_reason || `Low confidence margin (${preview.margin})`} — will be routed to Manual Review
                      </div>
                      {preview.clarification_prompt && (
                        <div className="space-y-1.5">
                          <div className="text-[11px] text-amber-900">{preview.clarification_prompt}</div>
                          <div className="flex flex-wrap gap-1.5">
                            {(preview.clarification_options || []).map((opt) => (
                              <button
                                key={opt.label}
                                type="button"
                                onClick={() =>
                                  setText((prev) => `${prev.trim()} (${opt.append})`.slice(0, 500))
                                }
                                className="px-2.5 py-1 rounded-lg bg-white border border-amber-300 hover:bg-amber-100 text-[11px] font-semibold text-amber-900 cursor-pointer"
                              >
                                + {opt.label}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-800 flex items-center gap-1.5">
                <MapPin className="w-4 h-4 text-teal-700" /> Incident Location
              </h3>
              <p className="text-xs text-slate-500">{gpsStatus}</p>
            </div>
            <button
              type="button"
              onClick={handleUseGps}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-medium"
            >
              <Navigation className="w-3.5 h-3.5 text-teal-700" /> Use GPS
            </button>
          </div>

          <LeafletMap
            center={[lat, lng]}
            zoom={15}
            heightClass="h-48"
            interactivePin
            pinPosition={[lat, lng]}
            onPinChange={(newLat, newLng) => {
              setLat(newLat);
              setLng(newLng);
              setGpsStatus(`Pin adjusted manually (${newLat}, ${newLng})`);
            }}
          />

          <div className="grid grid-cols-3 gap-2 text-xs">
            <div>
              <label className="text-slate-500 block mb-1">Ward</label>
              <select
                value={ward}
                onChange={(e) => setWard(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-2 bg-white"
              >
                {WARDS.map((w) => (
                  <option key={w} value={w}>
                    {w}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-slate-500 block mb-1">Latitude</label>
              <input
                type="number"
                step="0.0001"
                value={lat}
                onChange={(e) => setLat(Number(e.target.value))}
                className="w-full font-mono rounded-lg border border-slate-300 px-2.5 py-2 bg-slate-50"
              />
            </div>
            <div>
              <label className="text-slate-500 block mb-1">Longitude</label>
              <input
                type="number"
                step="0.0001"
                value={lng}
                onChange={(e) => setLng(Number(e.target.value))}
                className="w-full font-mono rounded-lg border border-slate-300 px-2.5 py-2 bg-slate-50"
              />
            </div>
          </div>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-800">Photographic Evidence (Optional)</h3>
              <p className="text-xs text-slate-500">Up to 3 JPEG/PNG photos stored with the ticket</p>
            </div>
            <span className="text-xs font-medium text-slate-500">{photos.length} of 3</span>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {photos.map((file, idx) => (
              <div key={idx} className="relative w-20 h-20 rounded-xl overflow-hidden border border-slate-200">
                <img src={URL.createObjectURL(file)} alt="Evidence" className="w-full h-full object-cover" />
                <button
                  type="button"
                  onClick={() => setPhotos((prev) => prev.filter((_, i) => i !== idx))}
                  className="absolute top-1 right-1 bg-slate-900/75 text-white rounded-full p-0.5"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            ))}
            {photos.length < 3 && (
              <label className="w-20 h-20 rounded-xl border-2 border-dashed border-slate-300 hover:border-teal-600 flex flex-col items-center justify-center cursor-pointer text-slate-500 hover:text-teal-700">
                <Camera className="w-5 h-5" />
                <span className="text-[11px] font-medium mt-1">Add Media</span>
                <input type="file" accept="image/png,image/jpeg" multiple onChange={handleFileChange} className="hidden" />
              </label>
            )}
          </div>
        </div>

        {error && (
          <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="w-full min-h-[48px] rounded-xl bg-teal-700 hover:bg-teal-800 disabled:bg-teal-400 text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-sm cursor-pointer"
        >
          {submitting ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" /> Processing Triage Ticket...
            </>
          ) : (
            <>
              <Send className="w-4 h-4" /> Submit Complaint
            </>
          )}
        </button>
      </form>

      {/* Dynamic Follow-Up Disambiguation Modal */}
      {followupOpen && followupData && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-5 space-y-4 shadow-xl">
            <div className="flex items-start justify-between gap-2">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-teal-700">
                  Quick Follow-Up Question
                </span>
                <h3 className="text-base font-bold text-slate-900 mt-0.5">
                  Help us route this directly without manual review
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setFollowupOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-sm text-slate-800 bg-slate-50 border border-slate-200 rounded-xl p-3">
              {followupData.followup_question}
            </p>

            <div className="space-y-2">
              {(followupData.followup_options || []).map((opt) => (
                <button
                  key={opt.label}
                  type="button"
                  disabled={submitting}
                  onClick={() => submitWithOptionalClarification(opt.append)}
                  className="w-full text-left px-3.5 py-2.5 rounded-xl border border-teal-200 bg-teal-50/50 hover:bg-teal-100 text-xs font-semibold text-teal-900 transition cursor-pointer"
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="pt-2 border-t border-slate-100 space-y-2">
              <label className="text-xs font-medium text-slate-600 block">
                Or describe the cause in your own words (English / Malayalam):
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={followupInput}
                  onChange={(e) => setFollowupInput(e.target.value)}
                  placeholder="e.g., blocked drain / ഓട അടഞ്ഞു"
                  className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
                <button
                  type="button"
                  disabled={submitting || followupInput.trim().length < 3}
                  onClick={() => submitWithOptionalClarification(followupInput.trim())}
                  className="px-3.5 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:bg-teal-400 text-white text-xs font-semibold cursor-pointer"
                >
                  Answer &amp; Submit
                </button>
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                disabled={submitting}
                onClick={() => submitWithOptionalClarification('')}
                className="text-xs text-slate-500 hover:text-slate-800 underline cursor-pointer"
              >
                Not sure — send to manual review anyway
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
