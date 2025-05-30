# Dockerfile for WebApp (Static Site)

# 1. Use a standard Nginx image as the base
FROM nginx:alpine

# 2. Copy the contents of the packages/webapp/build directory into the Nginx HTML directory
# Assuming the Docker build context is the root of the monorepo,
# the source path will be relative to that root.
COPY packages/webapp/build /usr/share/nginx/html

# 3. Nginx Configuration (Optional)
# No custom nginx.conf is included at this stage.
# The default Nginx configuration will serve files from /usr/share/nginx/html.
# If SPA routing (redirecting all 404s to index.html) is needed,
# a custom nginx.conf should be added. For example:
# COPY nginx.conf /etc/nginx/conf.d/default.conf

# 4. Expose port 80
EXPOSE 80

# Default command to start Nginx (already part of the base image)
# CMD ["nginx", "-g", "daemon off;"]
