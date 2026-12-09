import React, { useState } from 'react';
import { motion } from 'framer-motion';
import PropTradingCalendar from '../components/PropTradingCalendar';
import AccountSwitcher from '../components/AccountSwitcher';
import Loader from '../components/Loader';
import { useAccount } from '../context/AccountContext';
import { useCalendarAnalytics } from '../features/analytics/hooks/useCalendarAnalytics';

export default function CalendarPage({ onOpenAddTrade }) {
    const today = new Date();
    const [currentDate, setCurrentDate] = useState(new Date(today.getFullYear(), today.getMonth(), 1));
    const { accountParams } = useAccount();

    const { data, isLoading } = useCalendarAnalytics({
        year: currentDate.getFullYear(),
        month: currentDate.getMonth() + 1,
        accountParams,
    });

    const trades = data?.trades || [];

    return (
        <motion.div
            className="calendar-page-container"
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
            style={{ maxWidth: 'var(--container-max)', margin: '0 auto', padding: '1.5rem 1.5rem 3rem' }}
        >
            <AccountSwitcher className="calendar-account-switcher" />
            {isLoading ? (
                <Loader text="Forging Prop Performance Calendar" fullScreen />
            ) : (
                <PropTradingCalendar
                    trades={trades}
                    onOpenAddTrade={onOpenAddTrade}
                    currentDate={currentDate}
                    onMonthChange={setCurrentDate}
                />
            )}
        </motion.div>
    );
}
