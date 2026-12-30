import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Plus, X, Download, Upload } from 'lucide-react';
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
            toast.success(editData ? 'Trade updated.' : 'Trade saved.');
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
            toast.success('Trade deleted.');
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
            toast.success(`Deleted ${count} trade${count > 1 ? 's' : ''}.`);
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
                    <h1 className="trades-title">Trade Journal</h1>
                    <p className="trades-subtitle">Filter, review, and manage logged executions.</p>
                </div>
                <div className="trades-header-actions">
                    <Link to="/import" className="btn btn-glass">
                        <Upload size={14} /> Import CSV
                    </Link>
                    <button
                        type="button"
                        onClick={handleExportCSV}
                        className="btn btn-secondary"
                        title="Download CSV export"
                    >
                        <Download size={14} /> Export CSV
                    </button>
                    <button
                        type="button"
                        onClick={() => { setEditData(null); setIsModalOpen(true); }}
                        className="btn btn-primary"
                    >
                        <Plus size={14} strokeWidth={2.25} /> Log Trade
                    </button>
                </div>
            </div>

            <AccountSwitcher compact />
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
                <div className="trades-error-banner mobile-actions-below">
                    <span className="trades-error-text">Unable to load trade records from the server.</span>
                    <button type="button" onClick={() => refetch()} className="btn btn-secondary">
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
                title={`Delete ${selectedTradeIds.length} trades?`}
                description={`This permanently removes ${selectedTradeIds.length} selected trade${selectedTradeIds.length > 1 ? 's' : ''} from your journal. This action cannot be undone.`}
                isDeleting={bulkDeleteMutation.isPending}
            />

            {selectedImage && (
                <div className="trades-lightbox-backdrop" onClick={() => setSelectedImage(null)}>
                    <button type="button" onClick={() => setSelectedImage(null)} className="trades-lightbox-close" title="Close Viewer" aria-label="Close screenshot viewer">
                        <X size={20} />
                    </button>
                    <img
                        src={selectedImage}
                        alt="Trade chart screenshot"
                        className="trades-lightbox-img"
                        onClick={(e) => e.stopPropagation()}
                    />
                </div>
            )}
        </div>
    );
};

export default Trades;
