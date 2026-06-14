# -*- coding: utf-8 -*-

import json
import yaml
import os
import threading

import pytest
from unittest.mock import patch, sentinel, Mock

from freezegun import freeze_time
from botocore.exceptions import ClientError

from sceptre.template import Template
from sceptre.connection_manager import ConnectionManager
from sceptre.exceptions import UnsupportedTemplateFileTypeError
from sceptre.exceptions import TemplateSceptreHandlerError, TemplateNotFoundError
from sceptre.template_handlers import TemplateHandler


class MockTemplateHandler(TemplateHandler):
    def __init__(self, *args, **kwargs):
        super(MockTemplateHandler, self).__init__(*args, **kwargs)

    def schema(self):
        return {}

    def handle(self):
        return self.arguments["argument"]


class TestTemplate(object):
    def setup_method(self, test_method):
        self.region = "region"
        self.bucket_name = "bucket_name"
        self.stack_group_path = "stack_group_path"
        self.stack_name = "stack_name"

        connection_manager = Mock(spec=ConnectionManager)
        connection_manager.create_bucket_lock = threading.Lock()

        self.template = Template(
            name="template_name",
            handler_config={"type": "file", "path": "/folder/template.py"},
            sceptre_user_data={},
            stack_group_config={"project_path": "projects"},
            connection_manager=connection_manager,
        )

    def test_initialise_template_default_handler_type(self):
        template = Template(
            name="template_name",
            handler_config={"path": "/folder/template.py"},
            sceptre_user_data={},
            stack_group_config={},
            connection_manager={},
        )

        assert template.handler_config == {
            "type": "file",
            "path": "/folder/template.py",
        }

    def test_initialise_template(self):
        assert self.template.handler_config == {
            "type": "file",
            "path": "/folder/template.py",
        }
        assert self.template.name == "template_name"
        assert self.template.sceptre_user_data == {}
        assert self.template._body is None

    def test_repr(self):
        representation = self.template.__repr__()
        assert (
            representation == "sceptre.template.Template("
            "name='template_name', handler_config={'type': 'file', 'path': '/folder/template.py'}"
            ", sceptre_user_data={}, s3_details=None)"
        )

    def test_body_with_cache(self):
        self.template._body = sentinel.body
        body = self.template.body
        assert body == sentinel.body

    @freeze_time("2012-01-01")
    @patch("sceptre.template.Template._bucket_exists")
    def test_upload_to_s3_with_valid_s3_details(self, mock_bucket_exists):
        self.template._body = '{"template": "mock"}'
        mock_bucket_exists.return_value = True
        self.template.s3_details = {
            "bucket_name": "bucket-name",
            "bucket_key": "bucket-key",
        }

        self.template.upload_to_s3()

        (
            get_bucket_location_call,
            put_object_call,
        ) = self.template.connection_manager.call.call_args_list
        get_bucket_location_call.assert_called_once_with(
            service="s3",
            command="get_bucket_location",
            kwargs={"Bucket": "bucket-name"},
        )
        put_object_call.assert_called_once_with(
            service="s3",
            command="put_object",
            kwargs={
                "Bucket": "bucket-name",
                "Key": "bucket-key",
                "Body": '{"template": "mock"}',
                "ServerSideEncryption": "AES256",
            },
        )

    def test_domain_from_region(self):
        assert self.template._domain_from_region("us-east-1") == "com"
        assert self.template._domain_from_region("cn-north-1") == "com.cn"
        assert self.template._domain_from_region("cn-northwest-1") == "com.cn"

    def test_bucket_exists_with_bucket_that_exists(self):
        # connection_manager.call doesn't raise an exception, mimicing the
        # behaviour when head_bucket successfully executes.
        self.template.s3_details = {
            "bucket_name": "bucket-name",
            "bucket_key": "bucket-key",
        }

        assert self.template._bucket_exists() is True

    def test_create_bucket_with_unreadable_bucket(self):
        self.template.connection_manager.region = "eu-west-1"
        self.template.s3_details = {
            "bucket_name": "bucket-name",
            "bucket_key": "bucket-key",
        }

        self.template.connection_manager.call.side_effect = ClientError(
            {"Error": {"Code": 500, "Message": "Bucket Unreadable"}}, sentinel.operation
        )
        with pytest.raises(ClientError) as e:
            self.template._create_bucket()
            assert e.value.response["Error"]["Code"] == 500
            assert e.value.response["Error"]["Message"] == "Bucket Unreadable"

    def test_bucket_exists_with_non_existent_bucket(self):
        # connection_manager.call is called twice, and should throw the
        # Not Found ClientError only for the first call.
        self.template.s3_details = {
            "bucket_name": "bucket-name",
            "bucket_key": "bucket-key",
        }

        self.template.connection_manager.call.side_effect = [
            ClientError(
                {"Error": {"Code": 404, "Message": "Not Found"}}, sentinel.operation
            ),
            None,
        ]

        existance = self.template._bucket_exists()

        assert existance is False

    def test_create_bucket_in_us_east_1(self):
        # connection_manager.call is called twice, and should throw the
        # Not Found ClientError only for the first call.
        self.template.connection_manager.region = "us-east-1"
        self.template.s3_details = {
            "bucket_name": "bucket-name",
            "bucket_key": "bucket-key",
        }

        self.template._create_bucket()

        self.template.connection_manager.call.assert_any_call(
            service="s3", command="create_bucket", kwargs={"Bucket": "bucket-name"}
        )

    @patch("sceptre.template.Template.upload_to_s3")
    def test_get_boto_call_parameter_with_s3_details(self, mock_upload_to_s3):
        # self.stack._template = Mock(spec=Template)
        mock_upload_to_s3.return_value = sentinel.template_url
        self.template.s3_details = {
            "bucket_name": sentinel.bucket_name,
            "bucket_key": sentinel.bucket_key,
        }

        boto_parameter = self.template.get_boto_call_parameter()

        assert boto_parameter == {"TemplateURL": sentinel.template_url}

    def test_get_boto_call_parameter__has_s3_details_but_bucket_name_is_none__gets_template_body_dict(
        self,
    ):
        self.template._body = sentinel.body
        self.template.s3_details = {
            "bucket_name": None,
            "bucket_key": sentinel.bucket_key,
        }

        boto_parameter = self.template.get_boto_call_parameter()

        assert boto_parameter == {"TemplateBody": sentinel.body}

    def test_get_template_details_without_upload(self):
        self.template.s3_details = None
        self.template._body = sentinel.body
        boto_parameter = self.template.get_boto_call_parameter()

        assert boto_parameter == {"TemplateBody": sentinel.body}

    def test_body_with_json_template(self):
        self.template.name = "vpc"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures-vpc/templates/vpc.json"
        )
        output = self.template.body
        output_dict = yaml.safe_load(output)
        with open("tests/fixtures/templates/compiled_vpc.json", "r") as f:
            expected_output_dict = json.loads(f.read())
        assert output_dict == expected_output_dict

    def test_body_with_yaml_template(self):
        self.template.name = "vpc"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc.yaml"
        )
        output = self.template.body
        output_dict = yaml.safe_load(output)
        with open("tests/fixtures/templates/compiled_vpc.json", "r") as f:
            expected_output_dict = json.loads(f.read())
        assert output_dict == expected_output_dict

    def test_body_with_generic_template(self):
        self.template.name = "vpc"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc.template"
        )
        output = self.template.body
        output_dict = yaml.safe_load(output)
        with open("tests/fixtures/templates/compiled_vpc.json", "r") as f:
            expected_output_dict = json.loads(f.read())
        assert output_dict == expected_output_dict

    def test_body_with_chdir_template(self):
        self.template.sceptre_user_data = None
        self.template.name = "chdir"
        current_dir = os.getcwd()
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/chdir.py"
        )
        try:
            yaml.safe_load(self.template.body)
        except ValueError:
            assert False
        finally:
            os.chdir(current_dir)

    def test_body_with_missing_file(self):
        self.template.handler_config["path"] = "incorrect/template/path.py"
        with pytest.raises(TemplateNotFoundError):
            self.template.body

    def test_body_with_python_template(self):
        self.template.sceptre_user_data = None
        self.template.name = "vpc"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc.py"
        )
        actual_output = yaml.safe_load(self.template.body)
        with open("tests/fixtures/templates/compiled_vpc.json", "r") as f:
            expected_output = json.loads(f.read())
        assert actual_output == expected_output

    def test_body_with_python_template_with_sgt(self):
        self.template.sceptre_user_data = None
        self.template.name = "vpc_sgt"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc_sgt.py"
        )
        actual_output = yaml.safe_load(self.template.body)
        with open("tests/fixtures/templates/compiled_vpc.json", "r") as f:
            expected_output = json.loads(f.read())
        assert actual_output == expected_output

    def test_body_injects_yaml_start_marker(self):
        self.template.name = "vpc"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc.without_start_marker.yaml"
        )
        output = self.template.body
        with open("tests/fixtures/templates/vpc.yaml", "r") as f:
            expected_output = f.read()
        assert output == expected_output

    def test_body_with_existing_yaml_start_marker(self):
        self.template.name = "vpc"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc.yaml"
        )
        output = self.template.body
        with open("tests/fixtures/templates/vpc.yaml", "r") as f:
            expected_output = f.read()
        assert output == expected_output

    def test_body_with_existing_yaml_start_marker_j2(self):
        self.template.name = "vpc"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc.yaml.j2"
        )
        self.template.sceptre_user_data = {"vpc_id": "10.0.0.0/16"}
        output = self.template.body
        with open("tests/fixtures/templates/compiled_vpc.yaml", "r") as f:
            expected_output = f.read()
        assert output == expected_output.rstrip()

    def test_body_injects_sceptre_user_data(self):
        self.template.sceptre_user_data = {"cidr_block": "10.0.0.0/16"}
        self.template.name = "vpc_sud"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc_sud.py"
        )

        actual_output = yaml.safe_load(self.template.body)
        with open("tests/fixtures/templates/compiled_vpc_sud.json", "r") as f:
            expected_output = json.loads(f.read())
        assert actual_output == expected_output

    def test_body_injects_sceptre_user_data_incorrect_function(self):
        self.template.sceptre_user_data = {"cidr_block": "10.0.0.0/16"}
        self.template.name = "vpc_sud_incorrect_function"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc_sud_incorrect_function.py"
        )
        with pytest.raises(TemplateSceptreHandlerError):
            self.template.body

    def test_body_injects_sceptre_user_data_incorrect_handler(self):
        self.template.sceptre_user_data = {"cidr_block": "10.0.0.0/16"}
        self.template.name = "vpc_sud_incorrect_handler"
        self.template.handler_config["path"] = os.path.join(
            os.getcwd(), "tests/fixtures/templates/vpc_sud_incorrect_handler.py"
        )
        with pytest.raises(TypeError):
            self.template.body

    def test_body_with_incorrect_filetype(self):
        self.template.handler_config["path"] = "path/to/something.ext"
        with pytest.raises(UnsupportedTemplateFileTypeError):
            self.template.body

    def test_template_handler_is_called(self):
        self.template.handler_config = {
            "type": "test",
            "argument": sentinel.template_handler_argument,
        }

        self.template._registry = {"test": MockTemplateHandler}

        result = self.template.body
        assert result == "---\n" + str(sentinel.template_handler_argument)

    def test_body__handler_returns_bytes__decodes_to_string(self):
        class BytesHandler(TemplateHandler):
            def schema(self):
                return {}

            def handle(self):
                return b"template body as bytes"

        self.template.handler_config = {"type": "bytes_test"}
        self.template._registry = {"bytes_test": BytesHandler}

        result = self.template.body
        assert isinstance(result, str)
        assert "template body as bytes" in result

    def test_body__handler_returns_string_not_starting_with_yaml_marker__prepends_marker(self):
        class PlainHandler(TemplateHandler):
            def schema(self):
                return {}

            def handle(self):
                return "AWSTemplateFormatVersion: '2010-09-09'"

        self.template.handler_config = {"type": "plain_test"}
        self.template._registry = {"plain_test": PlainHandler}

        result = self.template.body
        assert result.startswith("---\n")

    def test_get_handler_of_type__unknown_type__raises_template_handler_not_found(self):
        from sceptre.exceptions import TemplateHandlerNotFoundError

        self.template._registry = {}
        with pytest.raises(TemplateHandlerNotFoundError):
            self.template._get_handler_of_type("nonexistent_type")

    def test_domain_from_region__cn_regions(self):
        assert Template._domain_from_region("cn-north-1") == "com.cn"
        assert Template._domain_from_region("cn-northwest-1") == "com.cn"

    def test_domain_from_region__standard_regions(self):
        assert Template._domain_from_region("us-east-1") == "com"
        assert Template._domain_from_region("eu-west-1") == "com"
        assert Template._domain_from_region("ap-southeast-1") == "com"

    def test_bucket_region__no_location_constraint__returns_us_east_1(self):
        self.template.s3_details = {"bucket_name": "my-bucket"}
        self.template.connection_manager.call.return_value = {
            "LocationConstraint": None
        }
        result = self.template._bucket_region("my-bucket")
        assert result == "us-east-1"

    def test_bucket_region__with_location_constraint(self):
        self.template.s3_details = {"bucket_name": "my-bucket"}
        self.template.connection_manager.call.return_value = {
            "LocationConstraint": "eu-west-1"
        }
        result = self.template._bucket_region("my-bucket")
        assert result == "eu-west-1"

    def test_bucket_exists__non_not_found_error__propagates(self):
        self.template.s3_details = {"bucket_name": "my-bucket"}
        self.template.connection_manager.call.side_effect = ClientError(
            {"Error": {"Code": "403", "Message": "Access Denied"}},
            sentinel.operation,
        )
        with pytest.raises(ClientError):
            self.template._bucket_exists()

    def test_create_bucket__non_us_east_1__includes_location_constraint(self):
        self.template.connection_manager.region = "eu-west-1"
        self.template.s3_details = {"bucket_name": "my-bucket"}
        self.template._create_bucket()
        self.template.connection_manager.call.assert_called_with(
            service="s3",
            command="create_bucket",
            kwargs={
                "Bucket": "my-bucket",
                "CreateBucketConfiguration": {
                    "LocationConstraint": "eu-west-1"
                },
            },
        )

    def test_upload_to_s3__creates_bucket_if_not_exists(self):
        self.template._body = '{"template": "mock"}'
        self.template.s3_details = {
            "bucket_name": "bucket-name",
            "bucket_key": "bucket-key",
        }
        self.template.connection_manager.region = "eu-west-1"

        # Simulate bucket not found, then create, then get location, then put
        self.template.connection_manager.call.side_effect = [
            ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadBucket"),
            None,  # create_bucket
            {"LocationConstraint": "eu-west-1"},  # get_bucket_location
            None,  # put_object
        ]
        url = self.template.upload_to_s3()
        assert "bucket-name" in url
        assert "bucket-key" in url

    def test_get_boto_call_parameter__s3_details_none__returns_template_body(self):
        self.template._body = sentinel.body
        self.template.s3_details = None
        result = self.template.get_boto_call_parameter()
        assert result == {"TemplateBody": sentinel.body}
