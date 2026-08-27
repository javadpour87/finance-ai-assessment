import { Metadata } from 'next';
import { AssessmentPortfolioView } from '@/features/portfolio/components/AssessmentPortfolioView';

export const metadata: Metadata = {
  title: 'Portfolio | FinPilot AI',
  description: 'Authenticated portfolio used by the investment strategy agent.',
};

export default function PortfolioPage() {
  return <AssessmentPortfolioView />;
}
