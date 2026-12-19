/** Functions the Android app exposes to the page. Undefined in a normal browser. */
export interface AndroidBridge {
  requestNotifications?: () => void;
  signIn?: (store: string) => void;
  claimEpic?: () => void;
  claimEpicOne?: (claimId: number) => void;
  signOut?: (store: string) => void;
}
export const bridge = (): AndroidBridge | undefined => (window as any).SteamRadarAndroid;
