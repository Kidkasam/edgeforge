import { useEffect } from 'react';
import '../features/landing/LandingPage.css';
import LandingHero from '../features/landing/LandingHero';
import {
    BrokerMarquee,
    HorizontalShowcase,
    HowItWorks,
    RealRiskAndInsights,
} from '../features/landing/LandingShowcaseSections';
import {
    BentoFeatures,
    FaqSection,
    LandingFooter,
    RadarCta,
    ToolsAndCompare,
} from '../features/landing/LandingBentoAndMore';

export default function Landing() {
    useEffect(() => {
        window.scrollTo(0, 0);
    }, []);

    return (
        <main className="ef-landing">
            <LandingHero />
            <BrokerMarquee />
            <RealRiskAndInsights />
            <HowItWorks />
            <HorizontalShowcase />
            <BentoFeatures />
            <FaqSection />
            <ToolsAndCompare />
            <RadarCta />
            <LandingFooter />
        </main>
    );
}
