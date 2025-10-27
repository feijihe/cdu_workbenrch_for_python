from app import create_app


if __name__ == '__main__':
    mb_server_app = create_app()

    mb_server_app.run('0.0.0.0', 5020)
