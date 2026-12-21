proxy_pass http://django;
proxy_http_version 1.1;
proxy_set_header Connection "";
proxy_set_header Host $host;
# Appends the real client address; Django reads it with NUM_PROXIES=1.
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $original_scheme;
proxy_read_timeout 120s;
