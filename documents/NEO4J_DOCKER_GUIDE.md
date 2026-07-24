Getting started with Neo4j in Docker
Docker can be downloaded for macOS, Windows, and Linux operating systems from https://www.docker.com/get-started/. DockerHub hosts an official Neo4j image that provides a standard, ready-to-run package of Neo4j Community Edition and Enterprise Edition for a variety of versions.

Getting the Neo4j image
Variants of the Neo4j image are tagged according to Community/Enterprise Edition and the operating system used as the base image.

Neo4j editions
Tags are available for both Community Edition and Enterprise Edition. Version-specific Enterprise Edition tags have an -enterprise suffix after the version number, for example: neo4j:2026.02.2-enterprise. Community Edition tags have no suffix, for example neo4j:2026.02.2. The latest Neo4j Enterprise Edition release is available as neo4j:enterprise.

Neo4j Enterprise Edition license
To use Neo4j Enterprise Edition, you must accept the license agreement by setting the environment variable NEO4J_ACCEPT_LICENSE_AGREEMENT=yes.

© Network Engine for Objects in Lund AB. 2023. All Rights Reserved. Use of this Software without a proper commercial license with Neo4j, Inc. or its affiliates is prohibited.

Email inquiries can be sent using the form Contact Neo4j.

More information is also available at: https://neo4j.com/licensing/

Base operating system
The Neo4j image is available with either debian:trixie-slim, debian:bullseye-slim, redhat/ubi10-minimal:latest, or redhat/ubi9-minimal:latest as the base image. Starting with 2026.01, the default is debian:trixie-slim (updated from debian:bullseye-slim).

If you are unsure which base image to use or have no preference, just use the default of neo4j:2026.02.2.

To specify which base image to use, the image tags optionally have a -trixie -bullseye, -ubi10, or -ubi9 suffix.

For example:

neo4j:2026.02.2-trixie              # debian 13 community
neo4j:2026.02.2-enterprise-bullseye # debian 11 enterprise
neo4j:2026.02.2-ubi9               # redhat UBI9 community
neo4j:2026.02.2-enterprise-ubi10   # redhat UBI10 enterprise
neo4j:2026.02.2                    # debian 13 community
neo4j:2026.02.2-enterprise         # debian 13 enterprise
Table 1. Base images and the corresponding tag suffix.
tag suffix	Base Image
-trixie

debian:trixie-slim

-bullseye

debian:bullseye-slim

-ubi10

redhat/ubi10-minimal:latest

-ubi9

redhat/ubi9-minimal:latest

unspecified

debian:trixie-slim

The Red Hat UBI9 variant images are only available from 5.17.0 and onwards. The Red Hat UBI10 variant images are only available from 2026.01.0 and onwards. The Debian 13 variant images are only available from 2026.01.0 and onwards. For earlier Neo4j versions, do not specify a base image.

Using the Neo4j Docker image
You can start a Neo4j container by using the following command. Note that this Neo4j container will not persist data between restarts and will have the default username/password.

docker run \
    --restart always \
    --publish=7474:7474 --publish=7687:7687 \
    neo4j:2026.02.2
You can try out your Neo4j container by opening http://localhost:7474/ (the Neo4j’s Browser interface) in a web browser. By default, Neo4j requires authentication and prompts you to log in with a username/password of neo4j/neo4j at the first connection. You are then prompted to set a new password.

The default minimum password length is 8 characters.

Use the dbms.security.auth_minimum_password_length configuration setting to change the default minimum value.

The following sections provide more information about how to set an initial password, configure Neo4j to persist data between restarts, and use the Neo4j Docker image.

Persisting data between restarts
The --volume option maps a local folder to the container, where you can persist data between restarts. To persist the contents of the database between containers, mount a volume to the /data directory on starting the container:

docker run \
    --restart always \
    --publish=7474:7474 --publish=7687:7687 \
    --env NEO4J_AUTH=neo4j/your_password \
    --volume=/path/to/your/data:/data \
    neo4j:2026.02.2
The folders that you want to mount must exist before starting Docker, otherwise, Neo4j fails to start due to permissions errors.

For more information about mounting volumes, see Persisting data with Docker volumes.

Using NEO4J_AUTH to set an initial password
When using Neo4j in a Docker container, you can set the initial password for the database directly by specifying the NEO4J_AUTH in your run directive:

docker run \
    --restart always \
    --publish=7474:7474 --publish=7687:7687 \
    --env NEO4J_AUTH=neo4j/your_password \
    neo4j:2026.02.2
Alternatively, you can disable authentication by specifying NEO4J_AUTH to none:

--env NEO4J_AUTH=none
Note that there is currently no way to change the initial username from neo4j.

Setting NEO4J_AUTH does not override the existing authentication.

If you have mounted a /data volume containing an existing database, setting NEO4J_AUTH will have no effect because that database already has authentication configured. The Neo4j Docker service will start, but you will need a username and password already associated with the database to log in.

Useful docker run options
This table lists some of the options available:

Table 2. Options for docker run
Option	Description	Example
--name

Name your container to avoid generic ID.

docker run --name myneo4j neo4j

-p

Specify which container port to expose.

docker run -p7687:7687 neo4j

-d

Detach container to run in the background.

docker run -d neo4j

-v

Bind mount a volume.

docker run -v $HOME/neo4j/data:/data neo4j

--env

Set config as environment variables for the Neo4j database.

docker run --env NEO4J_AUTH=neo4j/your_password neo4j

--user

Run neo4j as the given user, instead of neo4j.

docker run --user="$(id -u):$(id -g)" neo4j

--restart

Control whether Neo4j containers start automatically when they exit, or when Docker restarts.

docker run --restart always

--help

Output full list of docker run options

docker run --help

The --restart always option sets the Neo4j container (and Neo4j) to restart automatically whenever the Docker daemon is restarted.

If you no longer want to have the container auto-start on machine boot, you can disable this setting using the flag no, for example, docker update --restart=no <containerID>.
For more information on Docker restart policies, see the official Docker documentation.

Offline installation of Neo4j Docker image
Docker provides the docker save command for downloading an image into a .tar package so that it can be used offline, or transferred to a machine without internet access.

This is an example command to save the neo4j:2026.02.2 image to a .tar file:

docker save -o neo4j-2026.02.2.tar neo4j:2026.02.2
To load a docker image from a .tar file created by docker save, use the docker load command. For example:

docker load --input neo4j-2026.02.2.tar


Persisting data with Docker volumes
Docker containers are ephemeral. When a container is stopped, any data written to it is lost. Therefore, if you want to persist data when using Neo4j in Docker, you must mount storage to the container. Storages also allow you to get data in and out of the container.

Storage can be mounted to a container in two ways:

A folder on the host file system.

A Docker volume — a named storage location that is managed by Docker.

For instructions on how to mount storage to a Docker container, refer to the official Docker documentation Bind mounts and Volumes.

Neo4j provides several mount points for storage to simplify using Neo4j in Docker. The following sections describe the mount points and how to use them.

Neo4j mount points and permissions
The following table is a complete reference of the mount points recognized by the Neo4j Docker image, and file permissions.

All the listed mount points are optional. Neo4j can run in Docker without any volumes mounted at all. However, mounting storage to /data is considered essential for all but the most basic use cases.

Running containerized Neo4j without a /data mount results in unrecoverable data loss if anything happens to the container.

Table 1. Mount points for the Neo4j container
Mount point	Permissions required	Description
/data

read, write

The data store for the Neo4j database. See Mounting storage to /data.

/logs

read, write

Output directory for Neo4j logs. See Mounting storage to /logs.

/conf

read[1]

Pass configuration files to Neo4j on startup.
See Modify the default configuration.

/plugins

read[2]

Allows you to install plugins in containerized Neo4j.
See Plugins.

/licenses

read

Provide licenses for Neo4j and any plugins by mounting the license folder.
See Installing Plugin Licenses.

/import

read

Make csv and other importable files available to neo4j-admin import.

/ssl

read

Provide SSL certificates to Neo4j for message encryption.
See SSL encryption in a Neo4j Docker container

/metrics

write

Enterprise Edition Output directory for metrics files. See Metrics.

1. Write permissions are required when using the dump-config feature.
2. Write permissions are required when using the NEO4J_PLUGINS feature to download and store plugins.
Mounting storage to /data
Neo4j inside Docker stores database files in the /data folder. By mounting storage to /data, any data written to Neo4j will persist after the container is stopped.

Stopping the container and then restarting with the same folder mounted to /data starts a new containerized Neo4j instance with the same data.

If Neo4j could not properly close down, it may have left data in a bad state and is likely to fail on startup. This is the same as if Neo4j is run outside a container and not closed properly.

Example 1. Two ways to mount storage to the /data mount point
Mounting a folder to /data
docker run -it --rm \
   --volume $HOME/neo4j/data:/data \
   neo4j:2026.02.2
Creating a named volume and mounting it to /data
docker volume create neo4jdata 
docker run -it --rm \
   --volume neo4jdata:/data \  
   neo4j:2026.02.2
Create a Docker volume named neo4jdata.
Mount the volume name neo4jdata to /data.
Mounting storage to /logs
Neo4j logging output is written to files in the /logs directory. This directory is mounted as a /logs volume. By mounting storage to /logs, the log files become available outside the container.

For more information about configuring Neo4j, see Configuration.
For more information about the Neo4j log files, see Logging.

File permissions
For security reasons, by default, Neo4j runs as the neo4j user inside the container. This user has user ID 7474. If neo4j needs read or write access to a mounted folder, but does not have it, the folder will be automatically re-owned to 7474.

This is a convenient feature, so you do not have to worry about the finer details of file permissions in Docker and can get started more easily. It does however mean that mounted folders change ownership, and you may find you can no longer read your files without root access.

Docker run with --user flag
The --user flag to docker run forces Docker to run as the provided user. In this situation, if that user does not have the required read or write access to any mounted folders, Neo4j will fail to start.

Modify the default configuration
The default configuration provided by the Neo4j image is intended for learning about Neo4j but must be modified to make it suitable for production use. In particular, the default memory assignments to Neo4j are very limited (NEO4J_server_memory_pagecache_size=512M and NEO4J_server_memory_heap_max__size=512M), to allow multiple containers to be run on the same server. You can read more about configuring Neo4j in the Docker specific configuration settings.

There are three ways to modify the configuration:

Set environment variables.

Mount a /conf volume.

Build a new image.

Which one to choose depends on how much you need to customize the image.

For production use, it is recommended to use one of the latter two methods, replacing the entire configuration. This provides stability in the face of changes or additions to the default configuration in the image.

Environment variables
Pass environment variables to the container when you run it, for example:

docker run \
    --detach \
    --publish=7474:7474 --publish=7687:7687 \
    --volume=$HOME/neo4j/data:/data \
    --volume=$HOME/neo4j/logs:/logs \
    --env NEO4J_dbms_memory_pagecache_size=4G \
    neo4j:2026.02.2
Any configuration value (see Configuration settings) can be passed using the following naming scheme:

Prefix with NEO4J_.

Underscores must be written twice: _ is written as __.

Periods are converted to underscores: . is written as _.

As an example, db.tx_log.rotation.size could be set by specifying the following argument to Docker:

--env NEO4J_db_tx__log_rotation_size
Variables that can take multiple options, such as NEO4J_server_jvm_additional, must be defined just once, and include a concatenation of the multiple values. For example:

--env NEO4J_server_jvm_additional="-Dcom.sun.management.jmxremote.authenticate=true -Dcom.sun.management.jmxremote.ssl=false -Dcom.sun.management.jmxremote.password.file=$HOME/conf/jmx.password -Dcom.sun.management.jmxremote.access.file=$HOME/conf/jmx.access -Dcom.sun.management.jmxremote.port=3637"
Docker additional configuration settings via an environment variable for JVM do not override the default JVM configurations but are appended to them.

Mounting the /conf volume
To make arbitrary modifications to the Neo4j configuration, provide the container with a /conf volume:

docker run \
    --detach \
    --publish=7474:7474 --publish=7687:7687 \
    --volume=$HOME/neo4j/data:/data \
    --volume=$HOME/neo4j/logs:/logs \
    --volume=$HOME/neo4j/conf:/conf \
    neo4j:2026.02.2
The configuration files in the /conf volume override the files provided by the image. So if you want to change one value in a file, you must ensure that the rest of the file is complete and correct. Environment variables passed to the container by Docker override the values in configuration files in /conf volume.

If you use a configuration volume you must make sure to listen on all network interfaces. This can be done by setting server.default_listen_address=0.0.0.0.

To dump the initial set of configuration files, run the image with the dump-config command. You must set the neo4j user as the owner of $HOME/neo4j/conf to allow write access from the Neo4j Docker container:

sudo chown neo4j:neo4j $HOME/neo4j/conf
Processes in the Neo4j docker container run under the neo4j user by default.

docker run --rm \
    --volume=$HOME/neo4j/conf:/conf \
    neo4j:2026.02.2 dump-config
Customize а Neo4j Docker image
To customize a Neo4j Docker image, you create a custom Dockerfile based on a Neo4j image (using the FROM instruction), build that image, and run a container based on it.

It is recommended to specify an explicit version of the base Neo4j Docker image. For available Neo4j Docker images, see https://hub.docker.com/_/neo4j.

Additionally, you can pass EXTENSION_SCRIPT as an environment variable, pointing to a location in a folder you need to mount. You can use this script to perform an additional initialization or configuration of the environment, for example, loading credentials or dynamically setting neo4j.conf settings, etc. The Neo4j image entrypoint script will check for the presence of an EXTENSION_SCRIPT environment variable. If set, it will first execute the entrypoint code, then the extension script specified, and finally, it will start Neo4j.

The following is an example of how to create a custom Dockerfile based on a Neo4j image, build the image, and run a container based on it. It also shows how to use the EXTENSION_SCRIPT feature.

# Create a custom Dockerfile based on a Neo4j image:

/example/Dockerfile

FROM neo4j:2026.02.2-enterprise
COPY extension_script.sh /extension_script.sh
ENV EXTENSION_SCRIPT=/extension_script.sh

/example/extension_script.sh

echo "extension logic"

# Build the custom image:

docker build --file /example/Dockerfile --tag neo4j:2026.02.2-enterprise-custom-container-1 /example

# Create and run a container based on the custom image:

docker run --interactive --tty --name custom-container-1 -p7687:7687 -p7474:7474 -p7473:7473 --env NEO4J_AUTH=neo4j/your_password --env NEO4J_ACCEPT_LICENSE_AGREEMENT=yes neo4j:2026.02.2-enterprise-custom-container-1
The recommended best practices and methods for building efficient Docker images can be found at

Plugins
This page describes how to install plugins into a Neo4j instance running inside a Docker container. For instructions about plugins in general see Configuration → Plugins.

Installing plugins
To install plugins, including user-defined procedures, mount the folder or volume containing the plugin JARs to /plugins, for example:

docker run \
   --publish=7474:7474 --publish=7687:7687 \
   --volume=$HOME/neo4j/plugins:/plugins \
   neo4j:2026.02.2
Neo4j automatically loads any plugins found in the /plugins folder on startup.

NEO4J_PLUGINS utility
The Neo4j Docker image includes a startup script that can automatically download and configure certain Neo4j plugins at runtime.

This feature is intended to facilitate the use of the Neo4j plugins in development environments, but it is not recommended for production environments.

To use plugins in production with Neo4j Docker containers, see Install user-defined procedures.

The NEO4J_PLUGINS environment variable can be used to specify the plugins to install using this method. This should be set to a JSON-formatted list of the supported plugins.

Running Bloom in a Docker container requires Neo4j Docker image 4.2.3-enterprise or later.

If invalid NEO4J_PLUGINS values are passed, Neo4j returns a notification that the plugin is not known. For example, --env NEO4J_PLUGINS='["gds"]' returns the following notification:

Example output
"gds" is not a known Neo4j plugin. Options are:
apoc
apoc-extended
bloom
genai
graph-data-science
n10s
Example 1. Install the APOC Core plugin (apoc)
You can use the Docker argument --env NEO4J_PLUGINS='["apoc"]' and run the following command:

docker run -it --rm \
  --publish=7474:7474 --publish=7687:7687 \
  --env NEO4J_AUTH=none \
  --env NEO4J_PLUGINS='["apoc"]' \
  neo4j:2026.02.2
Example 2. Install the APOC Core plugin (apoc) and the Graph Data Science plugin (graph-data-science)
You can use the Docker argument --env NEO4J_PLUGINS='["apoc", "graph-data-science"]' and run the following command:

docker run -it --rm \
  --publish=7474:7474 --publish=7687:7687 \
  --env NEO4J_AUTH=none \
  --env NEO4J_PLUGINS='["apoc", "graph-data-science"]' \
  neo4j:2026.02.2
Storing downloaded plugins
In situations where bandwidth is limited, or Neo4j is stopped and started frequently, it may be desirable to download plugins once and re-use them rather than downloading them each time.

By using the NEO4J_PLUGINS utility in combination with mounting storage to /plugins, the plugin jars are downloaded into the /plugins folder. This can then be used again later to supply the same plugins to Neo4j without needing to set NEO4J_PLUGINS.

Example 3. Example of automatically downloading and re-using plugins with docker.
Get the APOC plugin and save it into $HOME/neo4j/plugins
docker run -it --rm \
  --publish=7474:7474 --publish=7687:7687 \
  --env NEO4J_AUTH=none \
  --env NEO4J_PLUGINS='["apoc"]' \
   --volume=$HOME/neo4j/plugins:/plugins \ 
  neo4j:2026.02.2
Mounts host folder $HOME/neo4j/plugins to /plugins.
Verify the apoc plugin is downloaded.
docker kill <containerID/name>
ls $HOME/neo4j/plugins
  apoc.jar
Start a new container and verify apoc is installed.
docker run -it --rm \
  --publish=7474:7474 --publish=7687:7687 \
  --env NEO4J_AUTH=none \
   --volume=$HOME/neo4j/plugins:/plugins \
  neo4j:2026.02.2

cypher-shell "RETURN apoc.version();"
Installing plugin licenses
If a plugin requires a license, the license file can be supplied to the container by mounting the folder or volume containing license file(s) to /licenses.

To check if the plugin requires a license, refer to the general plugin documentation.

Example 4. Installing plugins and licenses by mounting folders to the container
docker run \
   --publish=7474:7474 --publish=7687:7687 \
   --volume=$HOME/neo4j/plugins:/plugins \   
   --volume=$HOME/neo4j/licenses:/licenses \ 
   neo4j:2026.02.2
folder containing plugin jars.
folder containing license files.
The licenses must also be provided if using the NEO4J_PLUGINS utility to install the plugins.

Example 5. Installing plugins and licenses by mounting folders to the container using NEO4J_PLUGINS utility
docker run \
   --publish=7474:7474 --publish=7687:7687 \
   --env NEO4J_PLUGINS='["bloom"]' \
   --volume=$HOME/neo4j/licenses:/licenses \ 
   neo4j:2026.02.2
A folder containing license files.

Deploy a Neo4j standalone server using Docker Compose
You can deploy a Neo4j standalone server using Docker Compose by defining the container configuration in a docker-compose.yml file and authenticating with basic authentication or Docker secrets.

Deploy a Neo4j server using basic authentication mechanism
Before you start, verify that you have installed Docker Compose. For more information, see the Install Docker Compose official documentation.

Create a project folder where you will store your docker-compose.yml file and run your Neo4j server.

Prepare your docker-compose.yml file using the following example. For more information, see the Docker Compose official documentation on Docker Compose specification.

Example of a docker-compose.yml file
services:
  neo4j:
    image: neo4j:latest
    volumes:  
        - /$HOME/neo4j/logs:/logs
        - /$HOME/neo4j/config:/config
        - /$HOME/neo4j/data:/data
        - /$HOME/neo4j/plugins:/plugins
    environment:
        - NEO4J_AUTH=neo4j/your_password 
    ports:
      - "7474:7474"
      - "7687:7687"
    restart: always
Mount the /$HOME/neo4j/<..>: directories to local directories on your host machine to store logs, configuration, data, and plugins. For more information about mounting volumes, see Persisting data with Docker volumes.
Set the neo4j username and password.
Deploy your Neo4j server by running docker-compose up from your project folder.

docker-compose up -d
The -d flag starts the container in detached mode.

Deploy a Neo4j server with Docker secrets
Recommended
It is advisable not to store sensitive information, such as the database username and password, in the docker-compose.yml file. You can instead store your credentials in files and use them in your docker-compose.yml file without exposing their values.

Create a file, for example, neo4j_auth.txt, containing the username and password for the Neo4j server to be used as a Docker secret.

neo4j/your_password
Prepare your docker-compose.yml file using the following example. For more information, see the Docker Compose official documentation on Docker Compose specification.

Example of a docker-compose.yml file
services:
  neo4j:
    image: neo4j:latest
    volumes: 
        - /$HOME/neo4j/logs:/logs
        - /$HOME/neo4j/config:/config
        - /$HOME/neo4j/data:/data
        - /$HOME/neo4j/plugin:/plugins
    environment:
        - NEO4J_AUTH_FILE=/run/secrets/neo4j_auth_file 
    ports:
      - "7474:7474"
      - "7687:7687"
    restart: always
    secrets:
      - neo4j_auth_file 
secrets:
  neo4j_auth_file: 
    file: ./neo4j_auth.txt 
View all (4 more lines)
Mount the /$HOME/neo4j/<..>: directories to local directories on your host machine to store logs, configuration, data, and plugins.
Path to the secret (neo4j_auth_file) containing the neo4j username and password. The secret value is read from the file specified in the file attribute of the neo4j_auth_file secret. Multiple secrets can be defined in the secrets section of the neo4j service. Secrets only support environment variables starting with NEO4J_ and ending with _FILE.
The name of the secret, for example neo4j_auth_file.
Path to the neo4j_auth.txt file.
The name of the secret in the neo4j service.
The secret value overrides the equivalent environment variable if they are both defined. So, for example, if you also define an environment variable NEO4J_AUTH=neo4j/your_other_password in the environment section of the neo4j service, the value of NEO4J_AUTH_FILE will be the one used.

Deploy your Neo4j server by running docker-compose up from your project folder.

docker-compose up -d
The -d flag starts the container in detached mode.

Docker-specific operations
You can use the Neo4j tools when running Neo4j in a Docker container.

Use Neo4j Admin
The neo4j-admin CLI can be run locally within a container using the following command:

docker exec --interactive --tty <containerID/name> neo4j-admin <category> <command>
To determine the container ID or name, run docker ps to list the currently running Docker containers.

For more information about the neo4j-admin commands, see Neo4j Admin and Neo4j CLI.

Use Neo4j Import
The Neo4j Import tool can be run locally within a container using the following commands:

docker exec --interactive --tty <containerID/name> neo4j-admin database import full <options>
and

docker exec --interactive --tty <containerID/name> neo4j-admin database import incremental <options>
For more information about the commands' syntax and options, see Full import and Incremental import.

Prerequisites
Verify that you have created the folders that you want to mount as volumes to the Neo4j docker container.

Verify that the CSV files that you want to load into Neo4j are formatted as per CSV header format.

Verify that you have added the CSV files to the folder that will be mounted to /import in your container.

Import CSV files into the Neo4j Docker container using the Neo4j import tool
This is an example of how to start a container with mounted volumes /data and /import, to ensure the persistence of the data in them, and load the CSV files using the neo4j-admin database import full command. You can add the flag --rm to automatically remove the container’s file system when the container exits.

docker run --interactive --tty --rm \
    --publish=7474:7474 --publish=7687:7687 \
    --volume=$HOME/neo4j/data:/data \
    --volume=$HOME/neo4j/import:/import \
    neo4j:2026.02.2 \
neo4j-admin database import full --nodes=Movies=/import/movies_header.csv,/import/movies.csv \
--nodes=Actors=/import/actors_header.csv,/import/actors.csv \
--relationships=ACTED_IN=/import/roles_header.csv,/import/roles.csv databasename
Use Neo4j Admin for memory recommendations
The neo4j-admin server memory-recommendation command with the argument --docker outputs environmental variables that can be passed to a Neo4j docker container. The following example shows how neo4j-admin server memory-recommendation --docker provides a memory recommendation in a docker-friendly format.

Example 1. Invoke neo4j-admin server memory-recommendation --docker
bin/neo4j-admin server memory-recommendation --memory=16g --docker

...
...
...
 Based on the above, the following memory settings are recommended:
NEO4J_server_memory_heap_initial__size='5g'
NEO4J_server_memory_heap_max__size='5g'
NEO4J_server_memory_pagecache_size='7g'

# It is also recommended turning out-of-memory errors into full crashes,
 instead of allowing a partially crashed database to continue running:
NEO4J_server_jvm_additional='-XX:+ExitOnOutOfMemoryError'

...
...
Use Neo4j Admin report
The Neo4j Admin report tool generates a report of the status of a running Neo4j database.
In a containerized environment, its command neo4j-admin server report must be invoked using the script neo4j-admin-report. This ensures that the reporter is running with all the necessary file permissions required to analyze the running Neo4j processes. This script takes all the arguments of the neo4j-admin server report command.

It is possible to use docker exec to run neo4j-admin server report directly inside the container, but the file permissions required to access running processes and to write files to a mounted folder can be conflicting.

The neo4j-admin-report script is just a wrapper around neo4j-admin server report which automatically handles most permission problems.

Example 2. Example of getting a Neo4j report from a containerised Neo4j database
Start a Neo4j container and mount a folder for storing the reports.

docker run --interactive --tty --rm \
    --name=neo4j \
    --publish=7474:7474 --publish=7687:7687 \
    --volume=$HOME/neo4j/data:/data \
    --volume=$HOME/neo4j/reports:/reports \ 
    neo4j:2026.02.2
The output folder for the reports.
Then, using docker exec, run the neo4j-admin-report wrapper script, specifying the output directory for the reports.

docker exec --interactive --tty <containerID/name> \
    neo4j-admin-report \
        --to-path=/reports \ 
If no --to-path option is specified, the reports will be written to /tmp/reports.
The $HOME/neo4j/reports folder should now contain a zip file of reports.

Use Cypher Shell
The Cypher Shell can be run locally within a container using the following command:

docker exec --interactive --tty <containerID/name> cypher-shell <options>
For more information about the cypher-shell syntax and options, see Cypher Shell#cypher-shell-syntax[Syntax].

Retrieve data from a database in a Neo4j Docker container
The following is an example of how to use the cypher-shell command to retrieve data from the neo4j database.

Run a new container, mounting the same volume /data as in the import example.

docker run --interactive --tty --name <containerID/name> \
    --publish=7474:7474 --publish=7687:7687 \
    --volume=$HOME/neo4j/data:/data \
    neo4j:2026.02.2
Use the container ID or name to get into the container, and then, run the cypher-shell command and authenticate.

docker exec --interactive --tty <containerID/name> cypher-shell -u neo4j -p <password>
Retrieve some data.

 match (n:Actors)-[r]->(m:Movies) return n.name AS Actors, m.title AS Movies, m.year AS MovieYear;
+-------------------------------------------------------------+
| Actors               | Movies                   | MovieYear |
+-------------------------------------------------------------+
| "Keanu Reeves"       | "The Matrix Revolutions" | 2003      |
| "Keanu Reeves"       | "The Matrix Reloaded"    | 2003      |
| "Keanu Reeves"       | "The Matrix"             | 1999      |
| "Laurence Fishburne" | "The Matrix Revolutions" | 2003      |
| "Laurence Fishburne" | "The Matrix Reloaded"    | 2003      |
| "Laurence Fishburne" | "The Matrix"             | 1999      |
| "Carrie-Anne Moss"   | "The Matrix Revolutions" | 2003      |
| "Carrie-Anne Moss"   | "The Matrix Reloaded"    | 2003      |
| "Carrie-Anne Moss"   | "The Matrix"             | 1999      |
+-------------------------------------------------------------+

9 rows available after 61 ms, consumed after another 7 ms
Pass a Cypher script file to a Neo4j Docker container
There are different ways to pass a Cypher script file to a Neo4j Docker container, all of them using the Cypher Shell tool.

Using the --file option of the cypher-shell command followed by the file name. After the statements are executed cypher-shell shuts down.

Using the :source command followed by the file name when in the Cypher interactive shell.

Using the commands cat or curl with cypher-shell to pipe the contents of your script file into your container.

To use the --file option or the :source command of Cypher Shell, the Cypher script file must be readable from inside the container, otherwise cypher-shell will not be able to open the file. The folder containing the examples must be mounted to the container when the container is started.

The following are syntax examples of how to use these commands:

example.cypher script
match (n:Actors)-[r]->(m:Movies) return n.name AS Actors, m.title AS Movies, m.year AS MovieYear;
Invoke cypher-shell with the --file option
 Put the example.cypher file in the local folder ./examples.
 Start a Neo4j container and mount the ./examples folder inside the container:

docker run --rm \
--volume /path/to/local/examples:/examples \
--publish=7474:7474 \
--publish=7687:7687 \
--env NEO4J_AUTH=neo4j/your_password \
neo4j:2026.02.2
 Run the Cypher Shell tool with the --file option passing the example.cypher file:

docker exec --interactive --tty  cypher-shell -u neo4j -p  --file /examples/example.cypher
Use the :source command to run a Cypher script file
 Put the example.cypher file in the local folder ./examples.
 Start a Neo4j container and mount the ./examples folder inside the container:

docker run --rm \
--volume /path/to/local/examples:/examples \
--publish=7474:7474 \
--publish=7687:7687 \
--env NEO4J_AUTH=neo4j/your_password \
neo4j:2026.02.2
 Use the container ID or name to get into the container, and then, run the cypher-shell command and authenticate.

docker exec --interactive --tty  cypher-shell -u neo4j -p 

# Invoke the :source command followed by the file name.

neo4j@neo4j> :source example.cypher
Invoke curl with Cypher Shell
curl http://mysite.com/config/example.cypher | sudo docker exec --interactive <containerID/name> cypher-shell -u neo4j -p <password>
Invoke cat with Cypher Shell
cat example.cypher | sudo  docker exec --interactive  <containerID/name> cypher-shell -u neo4j -p <password>
Example output
Actors, Movies, MovieYear
"Keanu Reeves", "The Matrix Revolutions", 2003
"Keanu Reeves", "The Matrix Reloaded", 2003
"Keanu Reeves", "The Matrix", 1999
"Laurence Fishburne", "The Matrix Revolutions", 2003
"Laurence Fishburne", "The Matrix Reloaded", 2003
"Laurence Fishburne", "The Matrix", 1999
"Carrie-Anne Moss", "The Matrix Revolutions", 2003
"Carrie-Anne Moss", "The Matrix Reloaded", 2003
"Carrie-Anne Moss", "The Matrix", 1999
These commands take the contents of the script file and pass it into the Docker container using Cypher Shell. Then, they run a Cypher example, LOAD CSV dataset, which might be hosted somewhere on a server (with curl), create indexes, constraints, or do other administrative operations.


Dump and load a Neo4j database (offline)
The neo4j-admin database dump and neo4j-admin database load commands can be run locally to dump and load an offline database.

The following are examples of how to dump and load the default neo4j database. Because these commands are run on a stopped database, you have to launch a container for each operation (dump and load), with the --rm flag.

Example 1. Invoke neo4j-admin database dump to dump your database.
docker run --interactive --tty --rm \
   --volume=$HOME/neo4j/data:/data \  
   --volume=$HOME/neo4j/backups:/backups \  
   neo4j/neo4j-admin:2026.02.2 \
neo4j-admin database dump neo4j --to-path=/backups
The volume that contains the database that you want to dump.
The volume that will be used for the dumped database.
Example 2. Invoke neo4j-admin database load to load your data into the new database.
docker run --interactive --tty --rm \
    --volume=$HOME/neo4j/newdata:/data \ 
    --volume=$HOME/neo4j/backups:/backups \ 
    neo4j/neo4j-admin:2026.02.2 \
neo4j-admin database load neo4j --from-path=/backups
The volume that will contain the database, into which you want to load the dumped data.
The volume that stores the database dump.
Finally, you launch a container with the volume that contains the newly loaded database, and start using it.

Launching a container from restored data
docker run --interactive --tty --rm \
    --volume=$HOME/neo4j/newdata:/data \ 
    neo4j:2026.02.2

Back up and restore a Neo4j database (online)
Enterprise Edition
The Neo4j backup and restore commands can be run locally to backup and restore a live database.

You can also get a neo4j-admin image that can be run on a dedicated machine, under the terms of an existing Enterprise licensing agreement.

If Neo4j (a single instance or any member of a Neo4j cluster) is running inside a Docker container, you can use docker exec to invoke neo4-admin from inside the container and take a backup of a database.

Back up a database using docker exec
To back up a database, you must first mount the host backup folder onto the container. Because Docker does not allow new mounts to be added to a running container, you have to do this when starting the container.

Example 1. A docker run command that mounts the host backup folder to a Neo4j container.
docker run --name <container name> \
    --detach \
    --publish=7474:7474 --publish=7687:7687 \
    --volume=$HOME/neo4j-enterprise/data:/data \ 
    --volume=$HOME/neo4j-enterprise/backups:/backups \ 
    --user="$(id -u):$(id -g)" \
    --env NEO4J_ACCEPT_LICENSE_AGREEMENT=yes \ 
    --env NEO4J_server_backup_enabled=true \ 
    neo4j:2026.02.2-enterprise
The volume that contains the database that you want to back up.
The volume that will be used for the database backup.
The environment variable that accepts the Neo4j Enterprise Edition license agreement.
The environment variable that enables online backups.
Example 2. Invoke neo4j-admin database backup to back up an online database, using docker exec:
docker exec --interactive --tty <container name> neo4j-admin database backup --to-path=/backups <database name>
For more information on the neo4j-admin database backup syntax and options, see Back up an online database.

Back up a database using neo4j-admin image
To perform a backup, the cluster needs at least one server with backup enabled and the backup listen address port set and exposed. Ports cannot be exposed on a Docker container once it has started, so this must be done when starting the container.

Example 3. A docker run command that starts a database configured for backing up.
docker run \
    --detach \
    --publish=7474:7474 \
    --publish=7687:7687 \
    --publish=6362:6362 \ 
    --volume=$HOME/neo4j-enterprise/data:/data \ 
    --env NEO4J_ACCEPT_LICENSE_AGREEMENT=yes \ 
    --env NEO4J_server_backup_enabled=true \ 
    --env NEO4J_server_backup_listen__address=0.0.0.0:6362 \ 
    neo4j:2026.02.2-enterprise
The server.backup.listen_address port defined in 5.
The volume that contains the database that you want to back up.
The environment variable that accepts the Neo4j Enterprise Edition license agreement.
The environment variable that enables online backups.
The environment variable that sets the server.backup.listen_address.
Once you have a backup enabled cluster node, the neo4j/neo4j-admin:2026.02.2-enterprise docker image can be used to backup the database.

Example 4. Invoke neo4j-admin docker image to back up your database.
docker run --interactive --tty --rm \
   --volume=$HOME/neo4j-enterprise/backups:/backups \  
   --env NEO4J_ACCEPT_LICENSE_AGREEMENT=yes \ 
   neo4j/neo4j-admin:2026.02.2-enterprise \
      neo4j-admin database backup <database name> \
         --to-path=/backups \
         --from=<backup node IP address>:6362 
The volume that will be used for the backup database files.
The environment variable that accepts the Neo4j Enterprise Edition license agreement.
The IP address of the backup cluster node and the server.backup.listen_address port.
Restore a database using docker exec
The following are examples of how to restore a database backup on a stopped database in a running Neo4j instance.

Example 5. A docker run command that creates a container to be used for restoring a database backup.
docker run --name <container name> \
    --detach \
    --publish=7474:7474 --publish=7687:7687 \
    --volume=$HOME/neo4j-enterprise/data:/data \ 
    --volume=$HOME/neo4j-enterprise/backups:/backups \ 
    --user="$(id -u):$(id -g)" \
    --env NEO4J_ACCEPT_LICENSE_AGREEMENT=yes \ 
    neo4j:2026.02.2-enterprise
The volume that contains all your databases.
The volume that contains the database backup.
The environment variable that accepts the Neo4j Enterprise Edition license agreement.
Example 6. Invoke cypher-shell to stop the database that you want to use for the backup restore.
docker exec -it <containerID/name> cypher-shell -u neo4j -p <my-password> -d system "stop database <database name>;"
Example 7. Invoke neo4j-admin database restore to restore a database backup.
docker exec --interactive --tty <containerID/name> neo4j-admin database restore --from=/backups/<databasename>-<timestamp>.backup --overwrite-destination <database name>
Restore a database using neo4j-admin image
The neo4j-admin database restore action cannot be performed remotely, as it requires access to the neo4j /data folder. Consequently, backup files must be copied over to the new machine prior to a restore, and the neo4j-admin docker image must be run on the same machine as the database to be restored.

Example 8. A docker run command that creates a container to be used for restoring a database backup.
docker run --name <container name> \
    --detach \
    --volume=$HOME/neo4j-enterprise/data:/data \ 
    --env NEO4J_ACCEPT_LICENSE_AGREEMENT=yes \ 
    neo4j:2026.02.2-enterprise
The volume that contains, or will contain, all your database data.
The environment variable accepts the Neo4j Enterprise Edition license agreement.
Example 9. Stop the old database, then restore the backup database using neo4j/neo4j-admin:2026.02.2-enterprise. Finally start the database again containing the new data.
docker exec -it <containerID/name> cypher-shell -u neo4j -p <my-password> -d system "stop database <database name>;"
docker run --interactive --tty --rm \
   --volume=$HOME/neo4j-enterprise/data:/data \ 
   --volume=$HOME/neo4j-enterprise/backups:/backups \  
   --env NEO4J_ACCEPT_LICENSE_AGREEMENT=yes \ 
   neo4j/neo4j-admin:{neo4j-version-exact}-enterprise \
      neo4j-admin database restore \
         --from=/backups/<databasename>-<timestamp>.backup \
         --overwrite-destination \
          <database name> \
docker exec -it <containerID/name> cypher-shell -u neo4j -p <my-password> -d system "start database <database name>;"
The volume that contains, or will contain, all your database data. This must be the same data folder that the Neo4j DBMS container is using.
The volume that contains the database backup.
The environment variable that accepts the Neo4j Enterprise Edition license agreement.

SSL encryption in a Neo4j Docker container
Neo4j on Docker supports Neo4j’s native SSL Framework for setting up secure Bolt and HTTPS communications. To configure these settings in Docker, you either set them in the neo4j.conf file, or pass them to Docker as Docker environment variables.

Set up your certificate folders
Verify that you have SSL public certificate(s) and private key(s).

The certificates must be issued by a trusted certificate authority (CA), such as https://www.openssl.org/ or https://letsencrypt.org/.

The default file names are private.key and public.crt.

Create a local folder to store your certificates.

For example, $HOME/neo4j/certificates. This folder will be later mounted to /ssl of your container.

In your local folder (e.g. $HOME/neo4j/certificates), create a folder for the SSL policy of each of your communication channels that you want to secure. There, you will store your certificates and private keys.

It is recommended to use different certificates for the different communication channels (bolt and https).

In the following examples, <scope> substitutes the name of the communication channel.

 mkdir $HOME/neo4j/certificates/<scope>
In each of your <scope> folders, create a /trusted and a /revoked folder for the trusted and revoked certificates.

 mkdir $HOME/neo4j/certificates/<scope>/trusted
 mkdir $HOME/neo4j/certificates/<scope>/revoked
Finally, you add your certificates to the respective <scope> folder.

The <scope> folder(s) should now show the following listings:

 ls $HOME/neo4j/certificates/<scope>
-r-------- ... private.key
-rw-r--r-- ... public.crt
drwxr-xr-x ... revoked
drwxr-xr-x ... trusted
Configure SSL via neo4j.conf
In the neo4j.conf file, configure the following settings for the policies that you want to use:

 HTTPS SSL configuration
server.https.enabled=true
dbms.ssl.policy.https.enabled=true
dbms.ssl.policy.https.base_directory=certificates/https
dbms.ssl.policy.https.private_key=private.key
dbms.ssl.policy.https.public_certificate=public.crt
 Bolt SSL configuration
dbms.ssl.policy.bolt.enabled=true
dbms.ssl.policy.bolt.base_directory=certificates/bolt
dbms.ssl.policy.bolt.private_key=private.key
dbms.ssl.policy.bolt.public_certificate=public.crt
For more information on configuring SSL policies, see Configuration.

For more information on configuring network connectors, see Configure network connectors → Configuration options.

Example 1. A docker run command that launches a container with SSL policy enabled via neo4j.conf.
docker run \
    --publish=7473:7473 \ 
    --publish=7687:7687 \
    --user="$(id -u):$(id -g)" \ 
    --volume=$HOME/neo4j/certificates:/ssl \ 
    --volume=$HOME/neo4j/conf:/conf \ 
    neo4j:2026.02.2
The port to access the HTTPS endpoint.
Docker will be started as the current user (assuming the current user has read access to the certificates).
The volume that contains the SSL policies that you want to set up Neo4j to use.
The volume that contains the neo4j.conf file. In this example, the neo4j.conf is in the $HOME/neo4j/conf folder of the host.
Configure SSL via Docker environment variables
As an alternative to configuring SSL via the neo4j.conf file, you can set an SSL policy by passing its configuration values to the Neo4j Docker container as environment variables. For more information on how to convert the Neo4j settings to the form accepted by Docker, see Environment variables:

Example 2. A docker run command that launches a container with SSL policy enabled via Docker environment variables.
docker run \
    --publish=7473:7473 \ 
    --publish=7687:7687 \
    --user="$(id -u):$(id -g)" \ 
    --volume=$HOME/neo4j/certificates:/ssl \ 
    --env NEO4J_dbms_connector_https_enabled=true \ 
    --env NEO4J_dbms_ssl_policy_https_enabled=true \ 
    --env NEO4J_dbms_ssl_policy_https_base__directory=/ssl/https \ 
    neo4j:2026.02.2
The port to access the HTTPS endpoint.
Docker will be started as the current user (assuming the current user has read access to the certificates).
The volume that contains the SSL policies that you want to set up Neo4j to use.
The HTTPS connector is disabled by default. Therefore, you must set server.https.enabled to true, for Neo4j to be able to listen for incoming connections on the HTTPS port. However, for the Bolt SSL policy, you do not have to pass this parameter as the Bolt connector is enabled by default.
The SSL policy that you want to set up for Neo4j.
The base directory under which SSL certificates and keys are searched for. Note that the value is the docker volume folder /ssl/https and not the /certificate/https folder of the host.


