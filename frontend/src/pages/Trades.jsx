import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Plus, X, SlidersHorizontal, Download, Upload } from 'lucide-react';
import AddTradeModal from '../components/AddTradeModal';
import DeleteConfirmModal from '../components/DeleteConfirmModal';
import TradeDetailDrawer from '../components/TradeDetailDrawer';
import AccountSwitcher from '../components/AccountSwitcher';
import { useAccount } from '../hooks/useAccount';
import { useToast } from '../hooks/useToast';
import {
    useTradesQuery,
    useSaveTradeMutation,
    useDeleteTradeMutation,
    useBulkDeleteTradesMutation,
} from '../features/trades/hooks/useTrades';
import { exportTradesToCSV } from '../features/trades/utils/exportCsv';
import TradesSummaryStrip from '../features/trades/components/TradesSummaryStrip';
import TradesEnvMiniStrip from '../features/trades/components/TradesEnvMiniStrip';
import TradesFilterBar from '../features/trades/components/TradesFilterBar';
import TradesTable from '../features/trades/components/TradesTable';
import TradesPagination from '../features/trades/components/TradesPagination';
import TradesBatchBar from '../features/trades/components/TradesBatchBar';
import '../features/trades/Trades.css';

const INITIAL_FILTERS = {
    search: '',
    buy_sell: '',
    trading_session: '',
    outcome: '',
    date_from: '',
    date_to: '',
    ordering: '-trade_date,-created_at',
};

const Trades = () => {
    const { accountParams } = useAccount();
    const toast = useToast();

    const [currentPage, setCurrentPage] = useState(1);
    const [pageSize, setPageSize] = useState(10);
    const [searchInput, setSearchInput] = useState('');
    const [filters, setFilters] = useState(INITIAL_FILTERS);
    const [isModalOpen, setIsModalOpen] = useState(false);
    const [editData, setEditData] = useState(null);
    const [selectedImage, setSelectedImage] = useState(null);
    const [deleteModal, setDeleteModal] = useState({ open: false, id: null, name: '' });
    const [selectedTradeIds, setSelectedTradeIds] = useState([]);
    const [bulkDeleteModalOpen, setBulkDeleteModalOpen] = useState(false);
    const [expandedNoteTradeId, setExpandedNoteTradeId] = useState(null);
    const [inspectedTrade, setInspectedTrade] = useState(null);

    // 300ms debounce for search queries
    useEffect(() => {
        const timer = setTimeout(() => {
            setFilters((prev) => {
                if (prev.search === searchInput) return prev;
                return { ...prev, search: searchInput };
            });
            setCurrentPage(1);
            setSelectedTradeIds([]);
        }, 300);
        return () => clearTimeout(timer);
    }, [searchInput]);

    const queryParams = useMemo(
        () => ({ ...filters, ...accountParams, page: currentPage, page_size: pageSize }),
        [filters, accountParams, currentPage, pageSize]
    );

    const { data, isLoading, isFetching, isError, refetch } = useTradesQuery(queryParams);
    const saveMutation = useSaveTradeMutation();
    const deleteMutation = useDeleteTradeMutation();
    const bulkDeleteMutation = useBulkDeleteTradesMutation();

    const trades = useMemo(() => data?.results || [], [data]);
    const totalCount = data?.count ?? trades.length;
    const totalPages = Math.ceil(totalCount / pageSize) || 1;
    const loading = isLoading || isFetching;

    const handleFilterChange = (e) => {
        const { name, value } = e.target;
        setFilters((prev) => ({ ...prev, [name]: value }));
        setCurrentPage(1);
        setSelectedTradeIds([]);
    };

    const handleUpdateFilters = (patch) => {
        setFilters((prev) => ({ ...prev, ...patch }));
        setCurrentPage(1);
        setSelectedTradeIds([]);
    };

    const resetFilters = () => {
        setSearchInput('');
        setFilters(INITIAL_FILTERS);
        setCurrentPage(1);
        setSelectedTradeIds([]);
    };

    const toggleOrdering = (field) => {
        setFilters((prev) => {
            if (field === 'trade_date') {
                const isDesc = prev.ordering.startsWith('-trade_date');
                return { ...prev, ordering: isDesc ? 'trade_date,-created_at' : '-trade_date,-created_at' };
            }
            const isDesc = prev.ordering === `-${field}`;
            return { ...prev, ordering: isDesc ? field : `-${field}` };
        });
        setCurrentPage(1);
    };

    const currentPageTradeIds = useMemo(() => trades.map((t) => t.id), [trades]);
    const isAllPageSelected = currentPageTradeIds.length > 0 && currentPageTradeIds.every((id) => selectedTradeIds.includes(id));
    const isSomePageSelected = currentPageTradeIds.some((id) => selectedTradeIds.includes(id)) && !isAllPageSelected;

    const handleSelectTrade = (id) => {
        setSelectedTradeIds((prev) => (prev.includes(id) ? prev.filter((tid) => tid !== id) : [...prev, id]));
    };

    const handleSelectAllCurrentPage = () => {
        if (isAllPageSelected) {
            setSelectedTradeIds((prev) => prev.filter((id) => !currentPageTradeIds.includes(id)));
        } else {
            setSelectedTradeIds((prev) => Array.from(new Set([...prev, ...currentPageTradeIds])));
        }
    };

    const summary = useMemo(() => {
        let totalPnl = 0;
        let totalPips = 0;
        let wins = 0;
        trades.forEach((t) => {
            totalPnl += Number(t.profit_loss || 0);
            totalPips += Number(t.pips || 0);
            if (t.outcome === 'WIN') wins++;
        });
        const winRate = trades.length ? Math.round((wins / trades.length) * 100) : 0;
        return { totalPnl, totalPips, winRate, count: totalCount };
    }, [trades, totalCount]);

    const handleExportCSV = () => {
        const exported = exportTradesToCSV(trades);
        if (exported) {
            toast.success(`Exported ${trades.length} trade records to CSV.`);
        } else {
            toast.info('No trade records to export in the current view.');
        }
    };

    const handleSaveTrade = async (tradeData) => {
        try {
            await saveMutation.mutateAsync({ id: editData?.id, tradeData });
            setIsModalOpen(false);
            toast.success(editData ? 'Trade record updated.' : 'Trade logged to ledger.');
            setEditData(null);
        } catch (err) {
            console.error('Failed to save trade:', err);
            const errorMsg = err.response?.data
                ? Object.entries(err.response.data).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(' ') : v}`).join('; ')
                : err.message;
            toast.error(`Failed to save trade: ${errorMsg}`);
        }
    };

    const confirmDelete = async () => {
        if (!deleteModal.id) return;
        try {
            await deleteMutation.mutateAsync(deleteModal.id);
            setSelectedTradeIds((prev) => prev.filter((id) => id !== deleteModal.id));
            setDeleteModal({ open: false, id: null, name: '' });
            toast.success('Trade record deleted.');
        } catch (err) {
            console.error('Delete failed:', err);
            toast.error('Failed to delete trade.');
        }
    };

    const confirmBulkDelete = async () => {
        if (selectedTradeIds.length === 0) return;
        const count = selectedTradeIds.length;
        try {
            await bulkDeleteMutation.mutateAsync(selectedTradeIds);
            setSelectedTradeIds([]);
            setBulkDeleteModalOpen(false);
            toast.success(`Removed ${count} trade record${count > 1 ? 's' : ''}.`);
        } catch (err) {
            console.error('Batch delete failed:', err);
            toast.error('Failed to delete selected trades.');
        }
    };

    const hasActiveFilters = Boolean(
        searchInput || filters.search || filters.buy_sell || filters.trading_session || filters.outcome || filters.date_from || filters.date_to
    );

    return (
        <div className="trades-page-container">
            <div className="trades-header-row">
                <div>
                    <div className="trades-header-badge">
                        <SlidersHorizontal size={13} />
                        <span>Execution Ledger</span>
                    </div>
                    <h2 className="trades-title">Trade Journal</h2>
                    <p className="trades-subtitle">Audit, filter, and inspect your analytical trade logs.</p>
                </div>
                <div className="trades-header-actions">
                    <Link
                        to="/import"
                        className="btn btn-glass"
                        style={{ padding: '0.65rem 1.05rem', fontSize: '0.84rem' }}
                    >
                        <Upload size={16} /> Import CSV
                    </Link>
                    <button
                        onClick={handleExportCSV}
                        className="btn btn-secondary"
                        style={{ padding: '0.65rem 1.15rem', fontSize: '0.84rem' }}
                        title="Download CSV Ledger for Prop Firm Audits"
                    >
                        <Download size={16} /> Export CSV
                    </button>
                    <button
                        onClick={() => { setEditData(null); setIsModalOpen(true); }}
                        className="btn btn-primary"
                        style={{ padding: '0.65rem 1.4rem' }}
                    >
                        <Plus size={18} strokeWidth={2.5} /> Log New Trade
                    </button>
                </div>
            </div>

            <AccountSwitcher style={{ marginBottom: '1.25rem' }} />
            <TradesSummaryStrip summary={summary} />
            <TradesEnvMiniStrip />

            <TradesFilterBar
                searchInput={searchInput}
                onSearchChange={setSearchInput}
                onClearSearch={() => setSearchInput('')}
                filters={filters}
                onFilterChange={handleFilterChange}
                onUpdateFilters={handleUpdateFilters}
                onReset={resetFilters}
                hasActiveFilters={hasActiveFilters}
            />

            {isError && (
                <div
                    className="glass-card mobile-actions-below"
                    style={{
                        padding: '1rem 1.25rem',
                        borderColor: 'rgba(244, 63, 94, 0.35)',
                        justifyContent: 'space-between',
                        gap: '1rem',
                    }}
                >
                    <span style={{ color: 'var(--danger)', fontSize: '0.85rem', fontWeight: '700' }}>
                        Unable to load trade records from the server.
                    </span>
                    <button type="button" onClick={() => refetch()} className="btn btn-secondary" style={{ padding: '0.4rem 0.9rem', fontSize: '0.78rem' }}>
                        Retry
                    </button>
                </div>
            )}

            <div className="glass-card trades-table-card">
                <TradesTable
                    trades={trades}
                    loading={loading}
                    selectedTradeIds={selectedTradeIds}
                    isAllPageSelected={isAllPageSelected}
                    isSomePageSelected={isSomePageSelected}
                    onToggleAll={handleSelectAllCurrentPage}
                    onToggleOne={handleSelectTrade}
                    onToggleOrdering={toggleOrdering}
                    expandedNoteTradeId={expandedNoteTradeId}
                    onToggleNote={setExpandedNoteTradeId}
                    onViewScreenshot={setSelectedImage}
                    onInspect={setInspectedTrade}
                    onEdit={(trade) => { setEditData(trade); setIsModalOpen(true); }}
                    onDelete={(trade) => setDeleteModal({ open: true, id: trade.id, name: `${trade.market_pair} ${trade.buy_sell}` })}
                    hasActiveFilters={hasActiveFilters}
                    onResetFilters={resetFilters}
                    onOpenNewTrade={() => { setEditData(null); setIsModalOpen(true); }}
                />

                <TradesPagination
                    currentPage={currentPage}
                    totalPages={totalPages}
                    pageSize={pageSize}
                    totalCount={totalCount}
                    loading={loading}
                    onPageChange={setCurrentPage}
                    onPageSizeChange={(size) => { setPageSize(size); setCurrentPage(1); setSelectedTradeIds([]); }}
                />
            </div>

            <TradesBatchBar
                selectedCount={selectedTradeIds.length}
                onClear={() => setSelectedTradeIds([])}
                onDeleteSelected={() => setBulkDeleteModalOpen(true)}
            />

            <AddTradeModal
                isOpen={isModalOpen}
                onClose={() => { setIsModalOpen(false); setEditData(null); }}
                onSave={handleSaveTrade}
                editData={editData}
                isSaving={saveMutation.isPending}
            />

            <TradeDetailDrawer
                trade={inspectedTrade}
                onClose={() => setInspectedTrade(null)}
                onUpdated={(updated) => setInspectedTrade(updated)}
            />

            <DeleteConfirmModal
                isOpen={deleteModal.open}
                onClose={() => setDeleteModal({ open: false, id: null, name: '' })}
                onConfirm={confirmDelete}
                tradeName={deleteModal.name}
                isDeleting={deleteMutation.isPending}
            />

            <DeleteConfirmModal
                isOpen={bulkDeleteModalOpen}
                onClose={() => setBulkDeleteModalOpen(false)}
                onConfirm={confirmBulkDelete}
                title={`Erase ${selectedTradeIds.length} Ledger Records?`}
                description={`You are about to permanently remove ${selectedTradeIds.length} marked trade record${selectedTradeIds.length > 1 ? 's' : ''} from your sovereign ledger. This action cannot be reversed.`}
                isDeleting={bulkDeleteMutation.isPending}
            />

            {selectedImage && (
                <div className="trades-lightbox-backdrop" onClick={() => setSelectedImage(null)}>
                    <button onClick={() => setSelectedImage(null)} className="trades-lightbox-close" title="Close Viewer">
                        <X size={22} />
                    </button>
                    <img
                        src={selectedImage}
                        alt="Trade Chart Screenshot"
                        className="trades-lightbox-img"
                        onClick={(e) => e.stopPropagation()}
                    />
                </div>
            )}
        </div>
    );
};

export default Trades;
