# Optional cloud delivery

MediaButler uses local storage unless both cloud destinations are configured. The **Settings** page displays the deployment's configuration. For Docker, change the Compose environment for both the bot and dashboard and recreate them.

1. Configure a dedicated rclone remote with write access to your media destinations. rclone is included in the Docker image; install it separately for a non-Docker deployment.
2. Keep `TEMP_PATH` on a writable, persistent local volume. Mount the rclone configuration as a read-only file **only in the bot**. Keep the configuration and any API keys outside the repository and Docker image.
3. Set the following environment in both services, substituting your remote and folders:

   ```dotenv
   MEDIABUTLER_CLOUD_MOVIES=myremote:Movies
   MEDIABUTLER_CLOUD_TV=myremote:TV Shows
   MEDIABUTLER_RCLONE_CONFIG=/run/secrets/mediabutler-rclone.conf
   ```

   Optional `MEDIABUTLER_CLOUD_MOVIES_VIEW` and `MEDIABUTLER_CLOUD_TV_VIEW` point to read-only mounts visible to the bot. They help match existing folder names and let the bot confirm the verified files are visible on the mount. For Docker mounts that are recreated at runtime, configure appropriate bind propagation.

4. To notify Jellyfin after delivery, provide all four settings below to both services and mount the dedicated API key as a read-only file **only in the bot**. The library paths are **inside Jellyfin**, not host paths. Use a trusted internal connection or HTTPS for the API key.

   ```dotenv
   MEDIABUTLER_JELLYFIN_URL=http://jellyfin:8096
   MEDIABUTLER_JELLYFIN_KEY_FILE=/run/secrets/mediabutler-jellyfin.key
   MEDIABUTLER_JELLYFIN_MOVIES=/cloud/movies
   MEDIABUTLER_JELLYFIN_TV=/cloud/tv
   ```

The bot downloads into a private subfolder of `TEMP_PATH`, extracts supported archives and adds configured subtitles there. It uploads each file and then reads the full copy back to compare its size and SHA-256. An existing destination is never intentionally replaced: an identical file can be reused, while different bytes cause an error. Once the entire batch is verified, and any configured mount check and Jellyfin notification succeed, it removes the local files. Verification needs download bandwidth in addition to the original upload.

On a failed upload, conflict, failed verification or failed Jellyfin notification, the completed local copy remains in its `cloud-*` spool directory. Delivery is not automatically resumed after a restart. Check the failed download and its spool before retrying; a verified cloud object can be reused. No unrelated local or remote files are deleted.
