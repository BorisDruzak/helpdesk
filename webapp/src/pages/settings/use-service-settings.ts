import {useServiceSettingsState} from './use-service-settings-state';
import {useServiceSettingsActions} from './use-service-settings-actions';
import type { SettingsTab } from './settings-types';
export function useServiceSettings(initialTab?: SettingsTab){const state=useServiceSettingsState(initialTab);return {...state,...useServiceSettingsActions(state)};}
export type ServiceSettingsModel=ReturnType<typeof useServiceSettings>;
