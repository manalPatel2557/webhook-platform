# Backup image (DR-11, design C.5.8): the server's own pg_dump/pg_restore (same major version)
# plus age for encryption. Used by the backup service and the restore commands in docker-compose.yml.
FROM postgres:16-alpine@sha256:38fc304aa5b136f221507ef048367b45c83eb46f171b72bb944de128966a79d6
# gosu is unused (the image runs as postgres) and carries Go stdlib CVEs, so it is removed
RUN apk upgrade --no-cache && apk add --no-cache age \
 && rm /usr/local/bin/gosu \
 && mkdir -p /backups/local /backups/offsite \
 && chown postgres:postgres /backups/local /backups/offsite
COPY backup.sh restore.sh self-test.sh /backup/
# the image's postgres user; a new named volume takes the folder's owner from the image
USER postgres
