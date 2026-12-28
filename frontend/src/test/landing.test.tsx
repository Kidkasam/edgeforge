import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Landing from '../pages/Landing';

describe('EdgeForge Landing Page', () => {
    beforeEach(() => {
        window.scrollTo = () => {};
    });

    it('renders only real EdgeForge backend features without fake branding, reviews, pricing, or live dots', () => {
        const { container } = render(
            <MemoryRouter>
                <Landing />
            </MemoryRouter>,
        );

        expect(screen.getByRole('heading', { level: 1, name: /Track Every Rule\. Keep Your Edge\./i })).toBeInTheDocument();
        expect(screen.getAllByText('EdgeForge').length).toBeGreaterThanOrEqual(2);
        expect(container.textContent).not.toMatch(/UltraTrader|ySpace|Bybit|KuCoin|Bitget|600\+|100K\+|Cancel anytime|Rishi Raj/i);
        expect(container.querySelector('.live')).toBeNull();
        expect(container.querySelector('.rd-dot')).toBeNull();
    });

    it('opens FAQ answers covering real backend capabilities', () => {
        render(
            <MemoryRouter>
                <Landing />
            </MemoryRouter>,
        );

        const faqQuestion = screen.getByText('Which statement formats can I import?');
        fireEvent.click(faqQuestion);
        expect(screen.getByText(/dry-run preview, duplicate checks, and batch rollback/i)).toBeInTheDocument();
    });
});
