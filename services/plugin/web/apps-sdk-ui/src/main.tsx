import './main.css';
import { createRoot } from 'react-dom/client';
import {App} from './App';
import {followSystemTheme} from './appearance';
followSystemTheme();
createRoot(document.getElementById('root')!).render(<App/>);
