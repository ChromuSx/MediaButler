import { useEffect, useState } from 'react';
import { settingsAPI } from '../services/api';

function Setting({ label, value }) {
  return (
    <div className="min-w-0">
      <dt className="text-sm font-medium text-slate-300">{label}</dt>
      <dd className="mt-1 break-words text-white">{value}</dd>
    </div>
  );
}

export default function SettingsPage() {
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    settingsAPI.get().then(setSettings).catch(() => setError(true));
  }, []);

  if (error) return <p role="alert" className="text-red-400">Could not load settings.</p>;
  if (!settings) return <p className="text-slate-400">Loading settingsâ€¦</p>;

  const cloud = settings.storage_mode === 'cloud';
  const group = 'space-y-4 rounded-lg border border-slate-700 bg-slate-800 p-6';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings</h1>
        <p className="mt-2 text-slate-300">
          These values come from the deployment. To change them, update the environment and restart
          the bot and dashboard.
        </p>
      </div>
      <section className={group}>
        <h2 className="text-lg font-semibold text-white">Paths</h2>
        <p className="text-slate-300">
          {cloud ? 'Completed downloads are copied to cloud storage and verified before local removal.'
            : 'Completed downloads are placed in local media folders.'}
        </p>
        <dl className="space-y-4">
          <Setting label={cloud ? 'Movies destination' : 'Movies path'} value={settings.paths.movies_path} />
          <Setting label={cloud ? 'TV shows destination' : 'TV shows path'} value={settings.paths.tv_path} />
          <Setting label="Temporary download folder" value={settings.paths.download_path} />
          {cloud && <Setting label="Jellyfin updates" value={settings.jellyfin_updates ? 'Enabled' : 'Not configured'} />}
        </dl>
      </section>
      <section className={group}>
        <h2 className="text-lg font-semibold text-white">Limits</h2>
        <dl className="space-y-4">
          <Setting label="Max concurrent downloads" value={settings.limits.max_concurrent_downloads} />
          <Setting label="Minimum free space" value={settings.limits.min_free_space_gb + ' GiB'} />
        </dl>
      </section>
      <section className={group}>
        <h2 className="text-lg font-semibold text-white">TMDB integration</h2>
        <dl className="space-y-4">
          <Setting label="Status" value={settings.tmdb.enabled ? 'Enabled' : 'Disabled'} />
          <Setting label="Language" value={settings.tmdb.language} />
        </dl>
      </section>
    </div>
  );
}
