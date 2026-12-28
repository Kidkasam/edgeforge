import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bell, CheckCheck } from 'lucide-react';
import { notificationService } from '../services/api';
import { useAuth } from '../hooks/useAuth';
import '../features/platform/Platform.css';

export default function NotificationsBell() {
    const { isAuthenticated } = useAuth();
    const [isOpen, setIsOpen] = useState(false);
    const wrapRef = useRef<HTMLDivElement | null>(null);

    const { data: notifications = [], refetch } = useQuery({
        queryKey: ['notifications'],
        queryFn: notificationService.getNotifications,
        enabled: isAuthenticated,
        refetchInterval: 60000,
    });

    const unreadCount = notifications.filter((n) => !n.is_read).length;

    useEffect(() => {
        if (!isOpen) return undefined;
        const onDocClick = (event: MouseEvent) => {
            if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) {
                setIsOpen(false);
            }
        };
        document.addEventListener('mousedown', onDocClick);
        return () => document.removeEventListener('mousedown', onDocClick);
    }, [isOpen]);

    if (!isAuthenticated) return null;

    const handleMarkAll = async () => {
        await notificationService.markAllRead();
        await refetch();
    };

    const handleMarkOne = async (id: number) => {
        await notificationService.markRead(id);
        await refetch();
    };

    return (
        <div className="notif-wrapper" ref={wrapRef}>
            <button
                type="button"
                className="theme-toggle"
                aria-label="Risk and account notifications"
                aria-expanded={isOpen}
                onClick={() => setIsOpen((prev) => !prev)}
            >
                <Bell size={17} />
                {unreadCount > 0 && <span className="notif-badge-count">{unreadCount > 9 ? '9+' : unreadCount}</span>}
            </button>

            {isOpen && (
                <div className="notif-popover" role="region" aria-label="Notifications">
                    <div className="platform-drawer-header">
                        <span className="platform-card-title">Risk Alerts</span>
                        {unreadCount > 0 && (
                            <button type="button" className="btn btn-glass" onClick={handleMarkAll}>
                                <CheckCheck size={13} /> Mark All Read
                            </button>
                        )}
                    </div>
                    {notifications.length === 0 ? (
                        <div className="platform-empty">No alerts yet. Drawdown, consistency, and target alerts appear here.</div>
                    ) : (
                        notifications.map((n) => (
                            <div
                                key={n.id}
                                className={`notif-item ${n.is_read ? '' : 'unread'}`}
                            >
                                <div className="platform-card-header">
                                    <span className={`platform-tag ${n.severity === 'CRITICAL' ? 'platform-tag-danger' : n.severity === 'CAUTION' ? 'platform-tag-warn' : 'platform-tag-ok'}`}>
                                        {n.severity}
                                    </span>
                                    {!n.is_read && (
                                        <button type="button" className="platform-chip-btn" onClick={() => handleMarkOne(n.id)}>
                                            Dismiss
                                        </button>
                                    )}
                                </div>
                                <strong style={{ fontSize: '0.8rem', color: 'var(--text-primary)' }}>{n.title}</strong>
                                <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>{n.message}</span>
                            </div>
                        ))
                    )}
                </div>
            )}
        </div>
    );
}
