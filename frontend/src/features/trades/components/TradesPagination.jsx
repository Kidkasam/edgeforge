import React from 'react';
import { ChevronsLeft, ChevronLeft, ChevronRight, ChevronsRight } from 'lucide-react';

export default function TradesPagination({
    currentPage,
    totalPages,
    pageSize,
    totalCount,
    loading,
    onPageChange,
    onPageSizeChange,
}) {
    const startRecord = totalCount === 0 ? 0 : (currentPage - 1) * pageSize + 1;
    const endRecord = Math.min(currentPage * pageSize, totalCount);

    const renderPaginationNumbers = () => {
        const delta = 2;
        const range = [];
        const rangeWithDots = [];

        for (let i = 1; i <= totalPages; i++) {
            if (i === 1 || i === totalPages || (i >= currentPage - delta && i <= currentPage + delta)) {
                range.push(i);
            }
        }

        let last;
        for (const i of range) {
            if (last) {
                if (i - last === 2) rangeWithDots.push(last + 1);
                else if (i - last !== 1) rangeWithDots.push('...');
            }
            rangeWithDots.push(i);
            last = i;
        }

        return rangeWithDots.map((pageItem, idx) => {
            if (pageItem === '...') {
                return <span key={`dots-${idx}`} className="pagination-ellipsis">...</span>;
            }
            return (
                <button
                    key={`page-${pageItem}`}
                    onClick={() => onPageChange(pageItem)}
                    className={`pagination-num-btn ${currentPage === pageItem ? 'active' : ''}`}
                >
                    {pageItem}
                </button>
            );
        });
    };

    return (
        <div className="trades-pagination-bar">
            <div className="trades-pagination-info">
                <span>
                    Showing <strong className="font-tabular">{startRecord}–{endRecord}</strong> of <strong className="font-tabular">{totalCount}</strong> trades
                </span>
                <div className="trades-page-size-picker">
                    <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Per page:</span>
                    <select
                        value={pageSize}
                        onChange={(e) => onPageSizeChange(Number(e.target.value))}
                        className="trades-page-size-select"
                    >
                        <option value={10}>10</option>
                        <option value={25}>25</option>
                        <option value={50}>50</option>
                        <option value={100}>100</option>
                    </select>
                </div>
            </div>

            <div className="trades-pagination-controls">
                <button onClick={() => onPageChange(1)} disabled={currentPage <= 1 || loading} className="pagination-nav-btn" title="First Page">
                    <ChevronsLeft size={16} />
                </button>
                <button onClick={() => onPageChange(Math.max(currentPage - 1, 1))} disabled={currentPage <= 1 || loading} className="pagination-nav-btn" title="Previous Page">
                    <ChevronLeft size={16} />
                </button>
                <div className="pagination-numbers-wrap">{renderPaginationNumbers()}</div>
                <button onClick={() => onPageChange(Math.min(currentPage + 1, totalPages))} disabled={currentPage >= totalPages || loading} className="pagination-nav-btn" title="Next Page">
                    <ChevronRight size={16} />
                </button>
                <button onClick={() => onPageChange(totalPages)} disabled={currentPage >= totalPages || loading} className="pagination-nav-btn" title="Last Page">
                    <ChevronsRight size={16} />
                </button>
            </div>
        </div>
    );
}
