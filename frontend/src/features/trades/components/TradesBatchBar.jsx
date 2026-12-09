import React from 'react';
import { X, Trash2 } from 'lucide-react';

export default function TradesBatchBar({ selectedCount, onClear, onDeleteSelected }) {
    if (selectedCount === 0) return null;

    return (
        <div className="trades-batch-bar-container">
            <div className="trades-batch-bar">
                <div className="trades-batch-info">
                    <span className="trades-batch-count-badge">{selectedCount}</span>
                    <span className="trades-batch-text">
                        {selectedCount === 1 ? 'trade marked' : 'trades marked'}
                    </span>
                </div>

                <div className="trades-batch-actions">
                    <button
                        onClick={onClear}
                        className="btn btn-secondary trades-batch-btn-deselect"
                        title="Clear selection"
                    >
                        <X size={14} /> Deselect All
                    </button>
                    <button
                        onClick={onDeleteSelected}
                        className="trades-batch-btn-delete"
                        title="Delete selected trades"
                    >
                        <Trash2 size={15} /> Delete Selected ({selectedCount})
                    </button>
                </div>
            </div>
        </div>
    );
}
