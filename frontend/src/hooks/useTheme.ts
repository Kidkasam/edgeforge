import { useContext } from 'react';
import { ThemeContext, type ThemeContextValue } from '../context/contexts';

export const useTheme = (): ThemeContextValue => useContext(ThemeContext);
