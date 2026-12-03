"""The web app's routes, one module per area. ootk.web builds the app and holds what the areas
share (templates, the database connection, the card tables); each module here adds its routes
to it. A route reaches those shared pieces as web.<name> when it runs, so a test that patches
ootk.web patches them for every route."""
