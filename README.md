## Local Development

1. Clone the repository:
   ```sh
   git clone https://gitee.com/cm_14/cdu_workbenrch_for_python.git
   cd cdu_workbenrch_for_python
   ```

2. Create a virtual environment and install dependencies:
   ```sh
   python -m venv venv
   source venv/bin/activate  # On Windows use `venv\Scripts\activate`
   pip install -r requirements.txt
   ```

3. Run the application:
   ```sh
   python run.py
   # or
   hypercorn run:app --bind 0.0.0.0:5000
   ```

## Build and Run with Podman
1. Install Podman:
   **Debian**
      The podman package is available in the Debian 11 (Bullseye) repositories and later.

      ```sh
      sudo apt-get -y install podman
      ```
   - Follow the instructions for your operating system on the [Podman installation page](https://podman.io/getting-started/installation).


1. Build the Podman image:
   ```sh
   podman build -t cdu-workbench .
   ```

2. Run the container:
   ```sh
   podman run -d -p 5000:5000 -p 1161:1161 -p 5020:5020 --name cdu cdu-workbench:latest
   ```

3. Access the application:
   - Web UI: `http://localhost:5000`
   - Modbus TCP Server: `localhost:5020`
   - SNMP Server: `localhost:1161`


_note: The Modbus TCP Server and SNMP Server are running in the container. You can access them from the host machine._

## Reference
- [Podman](./docs/podman.md)