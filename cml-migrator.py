#!/usr/bin/env python3
"""
Cisco Modeling Lab (CML) Migration Tool
=====================================

A secure, enterprise-grade tool for migrating CML environments from version 2.x to 2.9.
This tool handles authentication, lab extraction, configuration backup, and preparation
for import into the new CML environment.

Author: Luca Cesari
License: MIT License
Version: 1.0.0
"""

import os
import sys
import json
import time
import logging
from pathlib import Path
from typing import Dict, List, Optional, Union, Tuple
from dataclasses import dataclass
from urllib.parse import urlparse
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import urllib3
from dotenv import load_dotenv
import yaml

# Carica automaticamente il file .env
load_dotenv()

# Disable SSL warnings only if explicitly configured
if os.getenv('DISABLE_SSL_WARNINGS', 'false').lower() == 'true':
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


@dataclass
class CMLConfig:
    """Configuration class for CML connection parameters."""
    host: str
    port: int = 443
    username: str = ""
    password: str = ""
    verify_ssl: bool = True
    timeout: int = 30
    max_retries: int = 3
    output_dir: str = "./Labs"
    convergence_timeout: int = 300


class CMLError(Exception):
    """Custom exception for CML operations."""
    pass


class CMLAuthError(CMLError):
    """Authentication-specific exception."""
    pass


class CMLMigrator:
    """
    Cisco Modeling Lab Migration Tool
    
    Handles secure connection, authentication, and migration operations
    for CML 2.x to 2.9 upgrade scenarios.
    """

    def __init__(self, config: CMLConfig):
        """
        Initialize the CML Migrator.
        
        Args:
            config: CMLConfig object with connection parameters
        """
        self.config = config
        self.base_url = f"https://{config.host}:{config.port}/api/v0"
        self.token: Optional[str] = None
        self.session = requests.Session()
        
        # Configure retry strategy
        retry_strategy = Retry(
            total=config.max_retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # Setup logging
        self.logger = self._setup_logging()
        
        # Create output directory
        self.output_path = Path(config.output_dir)
        self.output_path.mkdir(exist_ok=True)

    def _setup_logging(self) -> logging.Logger:
        """Configure logging for the migrator."""
        logger = logging.getLogger(__name__)
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
        return logger

    def _make_request(
        self, 
        method: str, 
        endpoint: str, 
        data: Optional[Dict] = None,
        headers: Optional[Dict] = None
    ) -> requests.Response:
        """
        Make a secure HTTP request with proper error handling.
        
        Args:
            method: HTTP method (GET, POST, PUT, etc.)
            endpoint: API endpoint path
            data: Request payload
            headers: Additional headers
            
        Returns:
            Response object
            
        Raises:
            CMLError: For API errors
            CMLAuthError: For authentication errors
        """
        url = f"{self.base_url}{endpoint}"
        
        # Default headers
        req_headers = {
            'Content-Type': 'application/json',
            'User-Agent': 'CML-Migrator/1.0'
        }
        
        # Add authorization header if token exists
        if self.token:
            req_headers['Authorization'] = f'Bearer {self.token}'
            
        # Merge custom headers
        if headers:
            req_headers.update(headers)
        
        try:
            response = self.session.request(
                method=method,
                url=url,
                headers=req_headers,
                json=data if data else None,
                verify=self.config.verify_ssl,
                timeout=self.config.timeout
            )
            
            # Handle authentication errors
            if response.status_code == 401:
                raise CMLAuthError("Authentication failed or token expired")
            elif response.status_code == 403:
                raise CMLAuthError("Access forbidden - insufficient privileges")
            elif not response.ok:
                raise CMLError(f"API request failed: {response.status_code} - {response.text}")
                
            return response
            
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Request exception: {e}")
            raise CMLError(f"Network error: {e}")

    def authenticate(self) -> bool:
        """
        Authenticate with CML and obtain access token.
        
        Returns:
            True if authentication successful, False otherwise
            
        Raises:
            CMLAuthError: If authentication fails
        """
        if not self.config.username or not self.config.password:
            raise CMLAuthError("Username and password must be provided")
            
        payload = {
            "username": self.config.username,
            "password": self.config.password
        }
        
        try:
            self.logger.info("Authenticating with CML server...")
            response = self._make_request("POST", "/authenticate", data=payload)
            
            # Extract token from response
            self.token = response.text.strip().strip('"')
            
            # Verify authentication
            if self._verify_auth():
                self.logger.info("Authentication successful")
                return True
            else:
                raise CMLAuthError("Token verification failed")
                
        except CMLError:
            self.logger.error("Authentication failed")
            raise

    def _verify_auth(self) -> bool:
        """Verify that the current token is valid."""
        try:
            response = self._make_request("GET", "/authok")
            return response.status_code == 200
        except CMLError:
            return False

    def get_labs(self) -> List[str]:
        """
        Retrieve list of all lab IDs.
        
        Returns:
            List of lab ID strings
        """
        self.logger.info("Retrieving lab list...")
        response = self._make_request("GET", "/labs")
        labs = response.json()
        
        self.logger.info(f"Found {len(labs)} labs")
        return labs

    def get_lab_info(self, lab_id: str) -> Dict:
        """
        Get detailed information about a specific lab.
        
        Args:
            lab_id: Laboratory identifier
            
        Returns:
            Dictionary containing lab information
        """
        response = self._make_request("GET", f"/labs/{lab_id}")
        return response.json()

    def start_lab(self, lab_id: str) -> bool:
        """
        Start a laboratory environment.
        
        Args:
            lab_id: Laboratory identifier
            
        Returns:
            True if successful, False otherwise
        """
        try:
            self.logger.info(f"Starting lab {lab_id}...")
            response = self._make_request("PUT", f"/labs/{lab_id}/start")
            self.logger.info(f"Lab {lab_id} started successfully")
            return True
        except CMLError as e:
            self.logger.error(f"Failed to start lab {lab_id}: {e}")
            return False

    def stop_lab(self, lab_id: str) -> bool:
        """
        Stop a laboratory environment.
        
        Args:
            lab_id: Laboratory identifier
            
        Returns:
            True if successful, False otherwise
        """
        try:
            self.logger.info(f"Stopping lab {lab_id}...")
            response = self._make_request("PUT", f"/labs/{lab_id}/stop")
            self.logger.info(f"Lab {lab_id} stopped successfully")
            return True
        except CMLError as e:
            self.logger.error(f"Failed to stop lab {lab_id}: {e}")
            return False

    def wait_for_convergence(self, lab_id: str) -> bool:
        """
        Wait for lab to fully converge.
        
        Args:
            lab_id: Laboratory identifier
            
        Returns:
            True if converged, False if timeout
        """
        self.logger.info(f"Waiting for lab {lab_id} to converge...")
        start_time = time.time()
        check_interval = 5
        
        while time.time() - start_time < self.config.convergence_timeout:
            try:
                response = self._make_request("GET", f"/labs/{lab_id}/check_if_converged")
                converged = response.json()
                
                if converged is True:
                    elapsed = time.time() - start_time
                    self.logger.info(f"Lab {lab_id} converged in {elapsed:.1f} seconds")
                    return True
                    
                self.logger.debug(f"Lab {lab_id} not yet converged, waiting...")
                time.sleep(check_interval)
                
            except CMLError as e:
                self.logger.warning(f"Error checking convergence: {e}")
                time.sleep(check_interval)
        
        self.logger.warning(f"Lab {lab_id} convergence timeout after {self.config.convergence_timeout}s")
        return False

    def get_lab_nodes(self, lab_id: str) -> List[str]:
        """
        Get list of node IDs in a lab.
        
        Args:
            lab_id: Laboratory identifier
            
        Returns:
            List of node IDs
        """
        response = self._make_request("GET", f"/labs/{lab_id}/nodes")
        return response.json()

    def extract_node_configuration(self, lab_id: str, node_id: str) -> bool:
        """
        Extract configuration from a specific node.
        
        Args:
            lab_id: Laboratory identifier
            node_id: Node identifier
            
        Returns:
            True if successful, False otherwise
        """
        for attempt in range(self.config.max_retries):
            try:
                self.logger.debug(f"Extracting config for node {node_id} (attempt {attempt + 1})")
                response = self._make_request(
                    "PUT", 
                    f"/labs/{lab_id}/nodes/{node_id}/extract_configuration"
                )
                return True
                
            except CMLError as e:
                if attempt == self.config.max_retries - 1:
                    self.logger.error(f"Failed to extract config for node {node_id}: {e}")
                    return False
                time.sleep(2 ** attempt)  # Exponential backoff
        
        return False

    def download_lab(self, lab_id: str, title: str) -> bool:
        """
        Download lab yaml file.
        
        Args:
            lab_id: Laboratory identifier
            title: Lab title for filename
            
        Returns:
            True if successful, False otherwise
        """
        try:
            self.logger.info(f"Downloading lab '{title}'...")
            response = self._make_request("GET", f"/labs/{lab_id}/download")
            
            # Sanitize filename
            safe_title = title.replace(' ', '_')
            filename = f"{safe_title}.yaml"
            filepath = self.output_path / filename
            
            # Check if file exists and is the same, skip if so
            if filepath.exists() and filepath.read_bytes() == response.content:
                self.logger.info(f"Skipping download of lab '{title}' as it already exists with the same content")
                return True
            
            # Write lab file
            with open(filepath, 'wb') as f:
                f.write(response.content)
                
            self.logger.info(f"Lab saved as: {filepath}")
            return True
            
        except (CMLError, IOError) as e:
            self.logger.error(f"Failed to download lab {lab_id}: {e}")
            return False

    def backup_lab(self, lab_id: str) -> bool:
        """
        Backup a single lab (complete process).
        
        Args:
            lab_id: Laboratory identifier
            
        Returns:
            True if migration successful, False otherwise
        """
        try:
            # Get lab information
            lab_info = self.get_lab_info(lab_id)
            lab_title = lab_info.get('lab_title', f'Lab_{lab_id}')
            lab_state = lab_info.get('state', '').lower()
            
            self.logger.info(f"Downloading lab: '{lab_title}' (ID: {lab_id})")
            
            # Start lab if not already started
            lab_was_stopped = lab_state != 'started'
            if lab_was_stopped:
                if not self.start_lab(lab_id):
                    return False
                    
                # Wait for convergence
                if not self.wait_for_convergence(lab_id):
                    self.logger.warning(f"Lab {lab_id} may not be fully converged")
            
            # Get nodes and extract configurations
            nodes = self.get_lab_nodes(lab_id)
            self.logger.info(f"Extracting configurations for {len(nodes)} nodes...")
            
            successful_extractions = 0
            for node_id in nodes:
                if self.extract_node_configuration(lab_id, node_id):
                    successful_extractions += 1
                time.sleep(1)  # Rate limiting
            
            self.logger.info(f"Extracted configs for {successful_extractions}/{len(nodes)} nodes")
            
            # Download lab yaml file
            if not self.download_lab(lab_id, lab_title):
                return False
            
            # Stop lab if we started it
            if lab_was_stopped:
                self.stop_lab(lab_id)
            
            self.logger.info(f"Successfully downloaded lab: '{lab_title}'")
            return True
            
        except CMLError as e:
            self.logger.error(f"Failed to migrate lab {lab_id}: {e}")
            return False

    def backup_all_labs(self) -> Tuple[int, int]:
        """
        Backup all labs in the environment.

        Returns:
            Tuple of (successful_backups, total_labs)
        """
        try:
            labs = self.get_labs()
            successful = 0
            
            self.logger.info(f"Starting downloading of {len(labs)} labs...")
            
            for i, lab_id in enumerate(labs, 1):
                self.logger.info(f"Processing lab {i}/{len(labs)}")

                if self.backup_lab(lab_id):
                    successful += 1
                
                # Small delay between labs
                if i < len(labs):
                    time.sleep(2)
            
            self.logger.info(f"Migration complete: {successful}/{len(labs)} labs successful")
            return successful, len(labs)
            
        except CMLError as e:
            self.logger.error(f"Migration failed: {e}")
            return 0, 0


    def import_lab(self, lab_file: Path) -> bool:
        """
        Import a single lab yaml file into the CML environment.

        Args:
            lab_file: Path to the lab yaml file

        Returns:
            True if import successful, False otherwise
        """
        try:
            self.logger.info(f"Importing lab from file: {lab_file}")

            # Read lab file content
            with open(lab_file, 'r') as f:
                lab_content = yaml.safe_load(f)

            # Make import request
            response = self._make_request("POST", "/import", data=lab_content)

            if response.status_code >= 200 and response.status_code < 300:
                self.logger.info(f"Lab imported successfully from {lab_file}")
                return True
            else:
                self.logger.error(f"Failed to import lab from {lab_file}: {response.status_code} - {response.text}")
                return False

        except (CMLError, IOError, yaml.YAMLError) as e:
            self.logger.error(f"Failed to import lab from {lab_file}: {e}")
            return False


    def import_all_labs(self) -> Tuple[int, int]:
        """
        Import all lab yaml files in the Labs folder into the CML environment.

        This method reads all yaml files in the Labs folder, and for each file,
        it calls the import_lab method to import the lab into the CML environment.

        Returns:
            Tuple of (successful_imports, total_labs)
        """
        try:
            # Get list of all lab yaml files in the Labs folder
            labs = list(self.output_path.glob("*.yaml"))

            if not labs:
                self.logger.warning("No lab yaml files found in the Labs folder")
                return 0, 0

            # Initialize counter for successful imports
            successful = 0

            self.logger.info(f"Starting importing of {len(labs)} labs...")

            # Iterate over all lab yaml files
            for i, lab_file in enumerate(labs, 1):
                self.logger.info(f"Processing lab {i}/{len(labs)}")

                # Check if lab file is None
                if lab_file is None:
                    self.logger.error("Lab file is null")
                    continue

                # Check if lab file does not exist
                if not lab_file.exists():
                    self.logger.error(f"Lab file {lab_file} does not exist")
                    continue

                # Check if path is not a file
                if not lab_file.is_file():
                    self.logger.error(f"Path {lab_file} is not a file")
                    continue

                # Call import_lab method to import the lab
                if self.import_lab(lab_file):
                    successful += 1
                
                # Small delay between labs
                if i < len(labs):
                    time.sleep(2)

            self.logger.info(f"Importing complete: {successful}/{len(labs)} labs successful")
            return successful, len(labs)
            
        except CMLError as e:
            self.logger.error(f"Importing failed due to a CML error: {e}")
            return 0, 0
        except IOError as e:
            self.logger.error(f"Importing failed due to an I/O error: {e}")
            return 0, 0



def load_config_from_env() -> CMLConfig:
    """Load configuration from environment variables."""
    return CMLConfig(
        host=os.getenv('CML_HOST', 'localhost'),
        port=int(os.getenv('CML_PORT', '443')),
        username=os.getenv('CML_USERNAME', ''),
        password=os.getenv('CML_PASSWORD', ''),
        verify_ssl=os.getenv('CML_VERIFY_SSL', 'true').lower() == 'true',
        timeout=int(os.getenv('CML_TIMEOUT', '30')),
        max_retries=int(os.getenv('CML_MAX_RETRIES', '3')),
        output_dir=os.getenv('CML_OUTPUT_DIR', './Labs'),
        convergence_timeout=int(os.getenv('CML_CONVERGENCE_TIMEOUT', '300'))
    )


def setup_migrator_for_import(config: CMLConfig) -> CMLMigrator:
    """Setup a new CMLMigrator with the given configuration."""
    migrator = CMLMigrator(config)
    migrator.base_url = f"https://{migrator.config.host}:{migrator.config.port}/api/v0"
    migrator.token = None  # Reset token
    migrator.session = requests.Session()  # Reset session
    migrator.output_path = Path(migrator.config.output_dir)
    migrator.output_path.mkdir(exist_ok=True)
    migrator.logger = migrator._setup_logging()  # Reset logger
    return migrator


def main():
    """Main entry point for the migration tool."""
    try:
        # Load configuration
        config = load_config_from_env()
        
        # Validate required configuration
        if not config.username or not config.password:
            print("Error: CML_USERNAME and CML_PASSWORD environment variables are required")
            sys.exit(1)
        
        # Initialize migrator
        migrator = CMLMigrator(config)
        
        # Authenticate
        if not migrator.authenticate():
            print("Authentication failed")
            sys.exit(1)
        
        # Run migration
        #successful, total = migrator.backup_all_labs()
        
        #if successful == total:
        #    print(f"✅ All {total} labs downloaded successfully!")
        #else:
        #    print(f"⚠️  {successful}/{total} labs downloaded successfully")
        

        # Ask the user to shut down CML 2.x and start CML 2.9
        input("Please shut down CML 2.x and start CML 2.9, then press Enter to continue...")

        # Ask the user to confirm the CML 2.9 details
        new_host = input(f"Enter CML 2.9 host (default: {config.host}): ") or config.host
        new_port = input(f"Enter CML 2.9 port (default: {config.port}): ") or config.port
        new_username = input(f"Enter CML 2.9 username (default: {config.username}): ") or config.username
        new_password = input(f"Enter CML 2.9 password (default: {config.password}): ") or config.password
        new_verify_ssl = input(f"Enter CML 2.9 verify_ssl (default: {config.verify_ssl}): ") or config.verify_ssl
        new_timeout = input(f"Enter CML 2.9 timeout (default: {config.timeout}): ") or config.timeout
        new_max_retries = input(f"Enter CML 2.9 max_retries (default: {config.max_retries}): ") or config.max_retries
        new_output_dir = input(f"Enter CML 2.9 output_dir (default: {config.output_dir}): ") or config.output_dir
        new_convergence_timeout = input(f"Enter CML 2.9 convergence_timeout (default: {config.convergence_timeout}): ") or config.convergence_timeout

        # Update the migrator with the new configuration
        config = CMLConfig(
            host=new_host,
            port=int(new_port),
            username=new_username,
            password=new_password,
            verify_ssl=bool(new_verify_ssl),
            timeout=int(new_timeout),
            max_retries=int(new_max_retries),
            output_dir=new_output_dir,
            convergence_timeout=int(new_convergence_timeout)
        )
        migrator = setup_migrator_for_import(config)
        # Authenticate with CML 2.9
        if not migrator.authenticate():
            print("Authentication to CML 2.9 failed")
            sys.exit(1)
        print("Authentication to CML 2.9 successful")
        print("Starting import of labs into CML 2.9...")
        # Run import
        successful, total = migrator.import_all_labs()

        if successful == total:
            print(f"✅ All {total} labs imported successfully!")
        else:
            print(f"⚠️  {successful}/{total} labs imported successfully")

        sys.exit(0 if successful == total else 1)

    except KeyboardInterrupt:
        print("\n🛑 Backup interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()