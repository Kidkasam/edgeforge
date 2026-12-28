import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { Plus, Save, Trash2 } from 'lucide-react';
import { economicEventService, journalService } from '../services/api';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import '../features/platform/Platform.css';

export default function NotebookPage() {
    const { isAuthenticated } = useAuth();
    const toast = useToast();
    const [searchParams, setSearchParams] = useSearchParams();
    const todayStr = new Date().toISOString().split('T')[0];
    const activeDate = searchParams.get('date') || todayStr;

    const { data: entries = [], refetch: refetchEntries } = useQuery({
        queryKey: ['journal', 'entries'],
        queryFn: () => journalService.getEntries(),
        enabled: isAuthenticated,
    });

    const { data: events = [], refetch: refetchEvents } = useQuery({
        queryKey: ['economic-events'],
        queryFn: () => economicEventService.getEvents(),
        enabled: isAuthenticated,
    });

    const activeEntry = entries.find((e) => e.entry_date === activeDate);
    const [form, setForm] = useState({
        pre_market_bias: activeEntry?.pre_market_bias || '',
        key_levels: activeEntry?.key_levels || '',
        macro_notes: activeEntry?.macro_notes || '',
        end_of_day_review: activeEntry?.end_of_day_review || '',
        mood: activeEntry?.mood || '',
        sleep_hours: activeEntry?.sleep_hours != null ? String(activeEntry.sleep_hours) : '',
        discipline_score: activeEntry?.discipline_score != null ? String(activeEntry.discipline_score) : '',
    });

    const selectDate = (nextDate: string) => {
        setSearchParams({ date: nextDate });
        const match = entries.find((e) => e.entry_date === nextDate);
        setForm({
            pre_market_bias: match?.pre_market_bias || '',
            key_levels: match?.key_levels || '',
            macro_notes: match?.macro_notes || '',
            end_of_day_review: match?.end_of_day_review || '',
            mood: match?.mood || '',
            sleep_hours: match?.sleep_hours != null ? String(match.sleep_hours) : '',
            discipline_score: match?.discipline_score != null ? String(match.discipline_score) : '',
        });
    };

    const handleSaveEntry = async (e: React.FormEvent) => {
        e.preventDefault();
        try {
            await journalService.upsertEntry({
                entry_date: activeDate,
                pre_market_bias: form.pre_market_bias,
                key_levels: form.key_levels,
                macro_notes: form.macro_notes,
                end_of_day_review: form.end_of_day_review,
                mood: form.mood,
                sleep_hours: form.sleep_hours ? Number(form.sleep_hours) : null,
                discipline_score: form.discipline_score ? Number(form.discipline_score) : null,
            });
            toast.success(`Saved notebook entry for ${activeDate}.`);
            await refetchEntries();
        } catch {
            toast.error('Failed to save daily notebook entry.');
        }
    };

    const [eventForm, setEventForm] = useState({
        title: '',
        currency: 'USD',
        impact: 'HIGH',
        event_time: `${todayStr}T13:30`,
        forecast: '',
        previous: '',
        buffer_minutes: '5',
    });

    const handleCreateEvent = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!eventForm.title.trim()) return;
        try {
            await economicEventService.createEvent({
                title: eventForm.title.trim(),
                currency: eventForm.currency.trim().toUpperCase(),
                impact: eventForm.impact,
                event_time: new Date(eventForm.event_time).toISOString(),
                forecast: eventForm.forecast,
                previous: eventForm.previous,
                buffer_minutes: Number(eventForm.buffer_minutes) || 5,
            });
            setEventForm((p) => ({ ...p, title: '', forecast: '', previous: '' }));
            toast.success('Macro news event added to guard calendar.');
            await refetchEvents();
        } catch {
            toast.error('Could not add economic event.');
        }
    };

    return (
        <div className="platform-page">
            <div className="platform-header">
                <div>
                    <h1 className="platform-title">Daily Notebook & Macro Guard</h1>
                    <p className="platform-subtitle">
                        Pre-market bias, key levels, discipline score, end-of-day reviews, and high-impact news window restrictions
                    </p>
                </div>
                <div className="platform-header-actions">
                    <input
                        type="date"
                        aria-label="Journal date"
                        className="input-field font-tabular"
                        value={activeDate}
                        onChange={(e) => selectDate(e.target.value)}
                    />
                </div>
            </div>

            <form className="platform-card" onSubmit={handleSaveEntry}>
                <div className="platform-card-header">
                    <h2 className="platform-card-title">Session Entry: {activeDate}</h2>
                    <button type="submit" className="btn btn-primary">
                        <Save size={14} /> Save Entry
                    </button>
                </div>

                <div className="platform-grid-3">
                    <div>
                        <label className="platform-field-label" htmlFor="nb-mood">Mental State</label>
                        <select id="nb-mood" className="input-field" value={form.mood} onChange={(e) => setForm((p) => ({ ...p, mood: e.target.value }))}>
                            <option value="">Unspecified</option>
                            <option value="CALM">Calm</option>
                            <option value="FOCUSED">Focused</option>
                            <option value="ANXIOUS">Anxious</option>
                            <option value="TILTED">Tilted</option>
                            <option value="FATIGUED">Fatigued</option>
                        </select>
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="nb-sleep">Sleep Hours</label>
                        <input id="nb-sleep" type="number" step="0.5" min="0" max="24" className="input-field font-tabular" value={form.sleep_hours} onChange={(e) => setForm((p) => ({ ...p, sleep_hours: e.target.value }))} />
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="nb-disc">Discipline Score (1–5)</label>
                        <input id="nb-disc" type="number" min="1" max="5" className="input-field font-tabular" value={form.discipline_score} onChange={(e) => setForm((p) => ({ ...p, discipline_score: e.target.value }))} />
                    </div>
                </div>

                <div className="platform-grid-2">
                    <div>
                        <label className="platform-field-label" htmlFor="nb-bias">Pre-Market Bias</label>
                        <textarea id="nb-bias" rows={3} className="input-field" value={form.pre_market_bias} onChange={(e) => setForm((p) => ({ ...p, pre_market_bias: e.target.value }))} />
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="nb-levels">Key Levels</label>
                        <textarea id="nb-levels" rows={3} className="input-field" value={form.key_levels} onChange={(e) => setForm((p) => ({ ...p, key_levels: e.target.value }))} />
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="nb-macro">Macro & News Notes</label>
                        <textarea id="nb-macro" rows={3} className="input-field" value={form.macro_notes} onChange={(e) => setForm((p) => ({ ...p, macro_notes: e.target.value }))} />
                    </div>
                    <div>
                        <label className="platform-field-label" htmlFor="nb-eod">End-of-Day Review</label>
                        <textarea id="nb-eod" rows={3} className="input-field" value={form.end_of_day_review} onChange={(e) => setForm((p) => ({ ...p, end_of_day_review: e.target.value }))} />
                    </div>
                </div>
            </form>

            <div className="platform-grid-2">
                <form className="platform-card" onSubmit={handleCreateEvent}>
                    <h2 className="platform-card-title">Add Economic Event (News Risk Guard)</h2>
                    <div className="platform-form-grid">
                        <div>
                            <label className="platform-field-label" htmlFor="ev-title">Event Title *</label>
                            <input id="ev-title" className="input-field" placeholder="e.g. US Non-Farm Payrolls" value={eventForm.title} onChange={(e) => setEventForm((p) => ({ ...p, title: e.target.value }))} required />
                        </div>
                        <div>
                            <label className="platform-field-label" htmlFor="ev-curr">Currency</label>
                            <input id="ev-curr" className="input-field" value={eventForm.currency} onChange={(e) => setEventForm((p) => ({ ...p, currency: e.target.value.toUpperCase() }))} />
                        </div>
                        <div>
                            <label className="platform-field-label" htmlFor="ev-impact">Impact</label>
                            <select id="ev-impact" className="input-field" value={eventForm.impact} onChange={(e) => setEventForm((p) => ({ ...p, impact: e.target.value }))}>
                                <option value="HIGH">High</option>
                                <option value="MEDIUM">Medium</option>
                                <option value="LOW">Low</option>
                            </select>
                        </div>
                        <div>
                            <label className="platform-field-label" htmlFor="ev-time">Event Time (Local)</label>
                            <input id="ev-time" type="datetime-local" className="input-field font-tabular" value={eventForm.event_time} onChange={(e) => setEventForm((p) => ({ ...p, event_time: e.target.value }))} required />
                        </div>
                        <div>
                            <label className="platform-field-label" htmlFor="ev-buf">Restricted Buffer (+/- min)</label>
                            <input id="ev-buf" type="number" min="1" max="60" className="input-field font-tabular" value={eventForm.buffer_minutes} onChange={(e) => setEventForm((p) => ({ ...p, buffer_minutes: e.target.value }))} />
                        </div>
                        <div>
                            <label className="platform-field-label" htmlFor="ev-fc">Forecast</label>
                            <input id="ev-fc" className="input-field" value={eventForm.forecast} onChange={(e) => setEventForm((p) => ({ ...p, forecast: e.target.value }))} />
                        </div>
                    </div>
                    <button type="submit" className="btn btn-secondary">
                        <Plus size={14} /> Add Event
                    </button>
                </form>

                <div className="platform-card">
                    <h2 className="platform-card-title">Recent Notebook & Macro Events</h2>
                    {events.length === 0 ? (
                        <div className="platform-empty">No macro news events scheduled yet.</div>
                    ) : (
                        <div className="platform-table-wrap">
                            <table className="platform-table">
                                <thead>
                                    <tr>
                                        <th>Currency</th>
                                        <th>Event</th>
                                        <th>Impact</th>
                                        <th className="num">Buffer</th>
                                        <th className="num">Action</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {events.map((ev) => (
                                        <tr key={ev.id}>
                                            <td>{ev.currency}</td>
                                            <td>{ev.title}</td>
                                            <td>
                                                <span className={`platform-tag ${ev.impact === 'HIGH' ? 'platform-tag-danger' : ev.impact === 'MEDIUM' ? 'platform-tag-warn' : ''}`}>
                                                    {ev.impact}
                                                </span>
                                            </td>
                                            <td className="num">±{ev.buffer_minutes}m</td>
                                            <td className="num">
                                                {!ev.is_global && (
                                                    <button type="button" className="btn btn-glass" onClick={async () => { await economicEventService.deleteEvent(ev.id); await refetchEvents(); }}>
                                                        <Trash2 size={13} />
                                                    </button>
                                                )}
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                    {entries.length > 0 && (
                        <div className="platform-chip-group">
                            {entries.slice(0, 8).map((en) => (
                                <button key={en.id} type="button" className={`platform-chip-btn font-tabular ${en.entry_date === activeDate ? 'active' : ''}`} onClick={() => selectDate(en.entry_date)}>
                                    {en.entry_date}
                                </button>
                            ))}
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}
