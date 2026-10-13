FROM nginx:1.27-alpine

RUN apk add --no-cache openssl

COPY nginx.conf /etc/nginx/conf.d/default.conf

COPY index.html /usr/share/nginx/html/index.html
COPY resources.html /usr/share/nginx/html/resources.html
COPY admin.html /usr/share/nginx/html/admin.html
COPY css/ /usr/share/nginx/html/css/
COPY js/ /usr/share/nginx/html/js/
COPY data/ /usr/share/nginx/html/data/

COPY docker-entrypoint.sh /docker-entrypoint.d/10-htpasswd.sh
RUN chmod +x /docker-entrypoint.d/10-htpasswd.sh

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD wget -q -O- http://127.0.0.1/ >/dev/null || exit 1
